"""Default source registry and SQLite seeding."""

from dataclasses import dataclass
from aiosqlite import Connection


@dataclass(frozen=True)
class DefaultSource:
    slug: str
    name: str
    source_type: str  # 'rss' | 'hn' | 'arxiv' | 'hf_papers' | 'github'
    url: str
    category: str     # 'lab_blog' | 'news' | 'research' | 'community' | 'code'
    enabled: bool = True


DEFAULT_SOURCES: list[DefaultSource] = [
    # Official AI Labs & Engineering Blogs
    DefaultSource(
        slug="openai-blog",
        name="OpenAI News",
        source_type="rss",
        url="https://openai.com/news/rss.xml",
        category="lab_blog",
    ),
    DefaultSource(
        slug="google-deepmind",
        name="Google DeepMind Blog",
        source_type="rss",
        url="https://deepmind.google/blog/rss.xml",
        category="lab_blog",
    ),
    DefaultSource(
        slug="huggingface-blog",
        name="Hugging Face Blog",
        source_type="rss",
        url="https://huggingface.co/blog/feed.xml",
        category="lab_blog",
    ),
    DefaultSource(
        slug="pytorch-blog",
        name="PyTorch Blog",
        source_type="rss",
        url="https://pytorch.org/feed.xml",
        category="lab_blog",
    ),
    DefaultSource(
        slug="nvidia-ai-blog",
        name="NVIDIA AI Blog",
        source_type="rss",
        url="https://blogs.nvidia.com/feed/",
        category="lab_blog",
    ),
    DefaultSource(
        slug="simon-willison",
        name="Simon Willison's Weblog",
        source_type="rss",
        url="https://simonwillison.net/atom/everything/",
        category="lab_blog",
    ),
    # AI Tech Journalism
    DefaultSource(
        slug="techcrunch-ai",
        name="TechCrunch AI",
        source_type="rss",
        url="https://techcrunch.com/category/artificial-intelligence/feed/",
        category="news",
    ),
    DefaultSource(
        slug="mit-tech-review-ai",
        name="MIT Technology Review AI",
        source_type="rss",
        url="https://www.technologyreview.com/topic/artificial-intelligence/feed",
        category="news",
    ),
    DefaultSource(
        slug="venturebeat-ai",
        name="VentureBeat AI",
        source_type="rss",
        url="https://venturebeat.com/category/ai/feed/",
        category="news",
    ),
    DefaultSource(
        slug="the-verge-ai",
        name="The Verge AI",
        source_type="rss",
        url="https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
        category="news",
    ),
    # Community Signal
    DefaultSource(
        slug="hacker-news-ai",
        name="Hacker News AI",
        source_type="hn",
        url="https://hn.algolia.com/api/v1/search_by_date?query=AI%20OR%20LLM%20OR%20agent%20OR%20inference%20OR%20transformer&tags=story&numericFilters=points%3E%3D40&hitsPerPage=25",
        category="community",
    ),
    # Research Papers
    DefaultSource(
        slug="arxiv-ai",
        name="arXiv AI/ML/CL/CV",
        source_type="arxiv",
        url="https://export.arxiv.org/api/query?search_query=cat:cs.AI+OR+cat:cs.LG+OR+cat:cs.CL+OR+cat:cs.CV+OR+cat:stat.ML&sortBy=submittedDate&sortOrder=descending&max_results=25",
        category="research",
    ),
    DefaultSource(
        slug="hf-daily-papers",
        name="Hugging Face Daily Papers",
        source_type="hf_papers",
        url="https://huggingface.co/api/daily_papers",
        category="research",
    ),
    # GitHub AI Repositories
    DefaultSource(
        slug="github-ai-trending",
        name="GitHub AI Repositories",
        source_type="github",
        url="https://api.github.com/search/repositories",
        category="code",
    ),
]


async def seed_default_sources(conn: Connection) -> None:
    """Insert default sources if missing without overwriting user-toggled flags."""
    for src in DEFAULT_SOURCES:
        await conn.execute(
            """
            INSERT OR IGNORE INTO sources (slug, name, source_type, url, category, enabled)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (src.slug, src.name, src.source_type, src.url, src.category, 1 if src.enabled else 0),
        )
    await conn.commit()
