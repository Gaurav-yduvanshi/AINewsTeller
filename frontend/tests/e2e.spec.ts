import { expect, test } from "@playwright/test";

test("PWA manifest, service worker, icons, and full user flows work end-to-end", async ({
  page,
  request,
  isMobile,
}) => {
  // 1. Verify PWA assets are served cleanly by single-server FastAPI
  const manifestRes = await request.get("/manifest.webmanifest");
  expect(manifestRes.status()).toBe(200);
  const manifest = await manifestRes.json();
  expect(manifest.short_name).toBe("ainews");
  expect(manifest.display).toBe("standalone");

  const swRes = await request.get("/sw.js");
  expect(swRes.status()).toBe(200);
  const iconRes = await request.get("/icons/icon-192.png");
  expect(iconRes.status()).toBe(200);

  // Verify EPUB & OPDS endpoints return valid downloadable/catalog responses
  const epubRes = await request.get("/api/epub?date=2026-12-03&edition=full");
  expect(epubRes.status()).toBe(200);
  expect(epubRes.headers()["content-type"]).toContain("application/epub+zip");

  const opdsRes = await request.get("/api/opds");
  expect(opdsRes.status()).toBe(200);
  expect(opdsRes.headers()["content-type"]).toContain("application/atom+xml");

  // 2. Load dashboard and verify consolidated AI World News card
  await page.goto("/");
  await expect(page.getByText("NVIDIA Releases Nemotron 3.5 Lightning MoE").first()).toBeVisible();
  await expect(page.getByText("+1 source")).toBeVisible();

  // Open detail modal & verify related coverage link
  await page.getByRole("button", { name: "Full briefing" }).first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page.getByText("Sources & Related Coverage (2)")).toBeVisible();
  await page.getByRole("button", { name: "Close detail dialog" }).click();

  // Ensure first story is bookmarked so it appears in Saved tab
  const bookmarkBtn = page
    .getByRole("button", { name: /^(Bookmark story|Remove bookmark)$/ })
    .first();
  if ((await bookmarkBtn.getAttribute("aria-label")) === "Bookmark story") {
    await bookmarkBtn.click();
  }

  const goTab = async (desktopName: string, mobileName: string) => {
    if (isMobile) {
      await page.getByRole("navigation", { name: "Mobile navigation" }).getByRole("button", { name: mobileName }).click();
    } else {
      await page.getByRole("navigation", { name: "Primary sections" }).getByRole("button", { name: desktopName }).click();
    }
  };

  // 3. Research & Code tab
  await goTab("Research & Code", "Papers");
  await expect(page.getByText("Adaptive Hybrid RAG with Cross-Encoder Distillation").first()).toBeVisible();
  await expect(page.getByText("acme/kv-router").first()).toBeVisible();

  // 4. Interview Radar + Daily Challenge + SM-2 Practice
  await goTab("Interview Radar", "Interview");
  await expect(page.getByText("Daily 5-Question Challenge (3)")).toBeVisible();
  await page.getByRole("button", { name: "Reveal Answer Framework" }).first().click();
  await page.getByRole("button", { name: "4 · Good" }).first().click();
  await expect(page.getByText(/Next: \d+d \(rep \d+\)/).first()).toBeVisible();

  // 5. In-App Digest Reader controls
  await goTab("Digest Reader", "Reader");
  await expect(page.getByText("In-App Digest Reader (offline-capable)")).toBeVisible();
  await page.getByLabel("Reader theme").selectOption("sepia");
  const chapterLabel = page.getByText(/Chapter \d+ of \d+/);
  const beforeText = (await chapterLabel.textContent()) || "";
  const currentNum = Number(beforeText.match(/Chapter (\d+)/)?.[1] ?? "1");
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByText(`Chapter ${currentNum + 1} of`)).toBeVisible();

  // 6. Saved tab preserves bookmarked item across reload
  await page.reload();
  await goTab("Saved", "Saved");
  await expect(page.getByText("NVIDIA Releases Nemotron 3.5 Lightning MoE").first()).toBeVisible();
});
