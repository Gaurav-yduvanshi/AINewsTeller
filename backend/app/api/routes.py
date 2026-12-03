"""Phase 1 REST API routes for ainews."""

import json
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from fastapi.responses import Response

from app.config import get_settings
from app.db.database import get_db, utc_now_iso
from app.export.epub_builder import EditionKind, edition_archive_path, generate_and_archive_edition
from app.export.opds import build_opds_date_xml, build_opds_root_xml
from app.ingestion.service import (
    current_digest_date,
    get_enrichment_health,
    get_item_by_id,
    get_run_by_id,
    list_archive_dates,
    query_digest,
    run_ingestion,
)
from app.schemas import (
    ArchiveDateOut,
    DigestResponse,
    DigestRunOut,
    HealthResponse,
    ItemOut,
    ItemPatchIn,
    ProviderHealthOut,
    ReadingProgressPayload,
    RefreshTriggerResponse,
    SourceOut,
    SourceUpdateIn,
    UserPreferencesPayload,
)

router = APIRouter(prefix="/api", tags=["ainews"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    settings = get_settings()
    db = get_db()
    provider, model = settings.resolve_active_provider()
    latest_run = await get_run_by_id(db)
    enrichment_health = await get_enrichment_health(db)
    return HealthResponse(
        status="ok",
        db_path=str(db.db_path),
        timezone=settings.timezone,
        active_provider=provider,
        active_model=model,
        latest_run=latest_run,
        enrichment_health=enrichment_health,
    )


@router.get("/enrichment/health", response_model=ProviderHealthOut)
async def enrichment_health() -> ProviderHealthOut:
    return await get_enrichment_health(get_db())


@router.get("/digest", response_model=DigestResponse)
async def get_digest(
    date: str | None = Query(default=None),
    section: str = Query(default="all", pattern="^(all|news|papers|repos|interview)$"),
    track: str | None = Query(default=None, pattern="^(applied_ml|system_design|research|industry)$"),
    topic: str | None = Query(default=None),
    q: str | None = Query(default=None),
    bookmarked: bool | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=250),
    offset: int = Query(default=0, ge=0),
) -> DigestResponse:
    return await query_digest(
        get_db(),
        get_settings(),
        date=date,
        section=section,
        track=track,
        topic=topic,
        q=q,
        bookmarked=bookmarked,
        limit=limit,
        offset=offset,
    )


@router.get("/archive/dates", response_model=list[ArchiveDateOut])
async def archive_dates() -> list[ArchiveDateOut]:
    return await list_archive_dates(get_db())


@router.get("/items/{item_id}", response_model=ItemOut)
async def get_item(item_id: int) -> ItemOut:
    item = await get_item_by_id(get_db(), item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return item


@router.patch("/items/{item_id}", response_model=ItemOut)
async def patch_item(item_id: int, payload: ItemPatchIn) -> ItemOut:
    db = get_db()
    updates: list[str] = []
    values: list[int] = []
    if payload.is_bookmarked is not None:
        updates.append("is_bookmarked = ?")
        values.append(1 if payload.is_bookmarked else 0)
    if payload.is_read is not None:
        updates.append("is_read = ?")
        values.append(1 if payload.is_read else 0)

    if updates:
        async with db.connect() as conn:
            cur = await conn.execute(
                f"UPDATE items SET {', '.join(updates)} WHERE id = ?",
                (*values, item_id),
            )
            await conn.commit()
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Item not found")

    item = await get_item_by_id(db, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return item


@router.post("/refresh", response_model=RefreshTriggerResponse)
async def trigger_refresh(
    background_tasks: BackgroundTasks,
    sync: bool = Query(default=False),
    force_reenrich: bool = Query(default=False),
) -> RefreshTriggerResponse:
    settings = get_settings()
    db = get_db()
    digest_date = current_digest_date(settings)
    acquired, run_id = await db.acquire_refresh_lock(
        digest_date,
        trigger_type="manual",
        lock_owner="api",
    )
    if not acquired:
        return RefreshTriggerResponse(
            accepted=False,
            already_running=True,
            run_id=run_id,
            message="A digest refresh is already in progress.",
        )

    if sync:
        await run_ingestion(
            db,
            settings,
            trigger_type="manual",
            lock_owner="api",
            digest_date=digest_date,
            preacquired_run_id=run_id,
            force_reenrich=force_reenrich,
        )
        return RefreshTriggerResponse(
            accepted=True,
            already_running=False,
            run_id=run_id,
            message="Digest refresh completed.",
        )

    background_tasks.add_task(
        run_ingestion,
        db,
        settings,
        trigger_type="manual",
        lock_owner="api",
        digest_date=digest_date,
        preacquired_run_id=run_id,
        force_reenrich=force_reenrich,
    )
    return RefreshTriggerResponse(
        accepted=True,
        already_running=False,
        run_id=run_id,
        message="Digest refresh started in background.",
    )


@router.get("/runs/latest", response_model=DigestRunOut | None)
async def latest_run() -> DigestRunOut | None:
    return await get_run_by_id(get_db())


@router.get("/runs/{run_id}", response_model=DigestRunOut)
async def get_run(run_id: int) -> DigestRunOut:
    run = await get_run_by_id(get_db(), run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@router.get("/sources", response_model=list[SourceOut])
async def list_sources() -> list[SourceOut]:
    db = get_db()
    async with db.connect() as conn:
        cur = await conn.execute("SELECT * FROM sources ORDER BY id ASC")
        rows = await cur.fetchall()
        return [
            SourceOut(
                id=int(r["id"]),
                slug=r["slug"],
                name=r["name"],
                source_type=r["source_type"],
                url=r["url"],
                category=r["category"],
                enabled=bool(r["enabled"]),
                last_fetched_at=r["last_fetched_at"],
                last_success_at=r["last_success_at"],
                consecutive_failures=int(r["consecutive_failures"]),
                last_error=r["last_error"],
            )
            for r in rows
        ]


@router.patch("/sources/{source_id}", response_model=SourceOut)
async def update_source(source_id: int, payload: SourceUpdateIn) -> SourceOut:
    db = get_db()
    async with db.connect() as conn:
        cur = await conn.execute(
            "UPDATE sources SET enabled = ? WHERE id = ?",
            (1 if payload.enabled else 0, source_id),
        )
        await conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Source not found")
        r_cur = await conn.execute("SELECT * FROM sources WHERE id = ?", (source_id,))
        r = await r_cur.fetchone()
        assert r is not None
        return SourceOut(
            id=int(r["id"]),
            slug=r["slug"],
            name=r["name"],
            source_type=r["source_type"],
            url=r["url"],
            category=r["category"],
            enabled=bool(r["enabled"]),
            last_fetched_at=r["last_fetched_at"],
            last_success_at=r["last_success_at"],
            consecutive_failures=int(r["consecutive_failures"]),
            last_error=r["last_error"],
        )


@router.get("/preferences", response_model=UserPreferencesPayload)
async def get_preferences() -> UserPreferencesPayload:
    db = get_db()
    async with db.connect() as conn:
        cur = await conn.execute(
            "SELECT value_json FROM user_preferences WHERE key = 'reader_settings'"
        )
        row = await cur.fetchone()
    if row is None:
        return UserPreferencesPayload()
    return UserPreferencesPayload.model_validate_json(row["value_json"])


@router.put("/preferences", response_model=UserPreferencesPayload)
async def put_preferences(payload: UserPreferencesPayload) -> UserPreferencesPayload:
    db = get_db()
    async with db.connect() as conn:
        await conn.execute(
            """
            INSERT INTO user_preferences (key, value_json, updated_at)
            VALUES ('reader_settings', ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value_json = excluded.value_json,
                updated_at = excluded.updated_at
            """,
            (payload.model_dump_json(), utc_now_iso()),
        )
        await conn.commit()
    return payload


@router.get("/reading-progress/{edition_key}", response_model=ReadingProgressPayload)
async def get_reading_progress(edition_key: str) -> ReadingProgressPayload:
    db = get_db()
    async with db.connect() as conn:
        cur = await conn.execute(
            "SELECT * FROM reading_progress WHERE edition_key = ?",
            (edition_key,),
        )
        row = await cur.fetchone()
    if row is None:
        return ReadingProgressPayload(edition_key=edition_key)
    return ReadingProgressPayload(
        edition_key=row["edition_key"],
        item_id=row["item_id"],
        chapter_index=int(row["chapter_index"]),
        scroll_pct=float(row["scroll_pct"]),
        updated_at=row["updated_at"],
    )


@router.put("/reading-progress", response_model=ReadingProgressPayload)
async def put_reading_progress(payload: ReadingProgressPayload) -> ReadingProgressPayload:
    db = get_db()
    now = utc_now_iso()
    async with db.connect() as conn:
        await conn.execute(
            """
            INSERT INTO reading_progress (edition_key, item_id, chapter_index, scroll_pct, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(edition_key) DO UPDATE SET
                item_id = excluded.item_id,
                chapter_index = excluded.chapter_index,
                scroll_pct = excluded.scroll_pct,
                updated_at = excluded.updated_at
            """,
            (payload.edition_key, payload.item_id, payload.chapter_index, payload.scroll_pct, now),
        )
        await conn.commit()
    return ReadingProgressPayload(
        edition_key=payload.edition_key,
        item_id=payload.item_id,
        chapter_index=payload.chapter_index,
        scroll_pct=payload.scroll_pct,
        updated_at=now,
    )


@router.get("/epub")
async def download_epub(
    date: str | None = Query(default=None),
    edition: EditionKind = Query(default="full"),
    regenerate: bool = Query(default=False),
) -> Response:
    settings = get_settings()
    db = get_db()
    if date and not regenerate and edition != "bookmarked":
        cached_path = edition_archive_path(settings.editions_dir, date, edition)
        if cached_path.is_file():
            return Response(
                content=cached_path.read_bytes(),
                media_type="application/epub+zip",
                headers={
                    "Content-Disposition": f'attachment; filename="ainews-{date}-{edition}.epub"'
                },
            )

    target_date, epub_bytes, _ = await generate_and_archive_edition(
        db,
        settings,
        digest_date=date,
        edition=edition,
        persist=(edition != "bookmarked"),
    )
    return Response(
        content=epub_bytes,
        media_type="application/epub+zip",
        headers={
            "Content-Disposition": f'attachment; filename="ainews-{target_date}-{edition}.epub"'
        },
    )


@router.get("/opds")
async def opds_root() -> Response:
    dates = await list_archive_dates(get_db())
    xml_body = build_opds_root_xml(dates)
    return Response(
        content=xml_body,
        media_type="application/atom+xml;profile=opds-catalog;kind=navigation",
    )


@router.get("/opds/{digest_date}")
async def opds_date(digest_date: str) -> Response:
    xml_body = build_opds_date_xml(digest_date)
    return Response(
        content=xml_body,
        media_type="application/atom+xml;profile=opds-catalog;kind=acquisition",
    )
