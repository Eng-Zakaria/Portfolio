# Writing articles on the portfolio

## The 3-step flow

1. Write a Markdown file:
   - `articles/_drafts/my-post-title.md` while you're still working on it. This folder is git-ignored,
     so it stays on your PC and never goes public.
   - Move it to `articles/posts/my-post-title.md` when it's ready to publish.
2. Build:
   ```bash
   python scripts/build_articles.py            # published posts only
   python scripts/build_articles.py --drafts   # preview drafts locally too
   ```
3. Run a normal build (without `--drafts`), then commit and push. GitHub Pages publishes within a minute.

The file name becomes the URL: `posts/fail-open-nightly-recommender.md` turns into
`/articles/fail-open-nightly-recommender.html`. Use lowercase words joined by dashes.

## Front matter (top of every file)

```yaml
---
title: "Your headline"
date: 2026-11-15
summary: "One or two sentences. Shown on cards, in the RSS feed, and in Google results."
tags: [Airflow, Data Quality]
medium: https://eng-zakaria.medium.com/...   # optional: adds an "Also on Medium" button
cover: images/my-post-title/cover.png        # optional: put images in articles/images/<slug>/
draft: true                                  # optional: keeps a post in posts/ unpublished
---
```

## What you can use in the body

- `## Headings` and `### Subheadings` (3 or more of them add an "On this page" table of contents)
- Code blocks with a language for highlighting: ```` ```python ````, ```` ```sql ````, ```` ```yaml ````
- Tables, footnotes `[^1]`, images `![alt text](images/my-post-title/chart.png)`
- Callouts:
  ```
  !!! note "Title"
      Indented text inside the box. Use note, tip, or warning.
  ```

## What the build gives you automatically

Each post gets:
- reading time and a reading progress bar
- a table of contents and copy buttons on code blocks
- share buttons for LinkedIn, X, WhatsApp, copy link, and the phone's share sheet
- links to the newer and older posts
- SEO tags (canonical URL, `BlogPosting` structured data)

The build also updates:
- the article list, with topic filters
- `feed.xml` (RSS) and `sitemap.xml`
- the 3 latest posts on the home page's Writing section

## Cross-posting to Medium

Medium drops tables and callout boxes, and it can't show SVG. So don't import the page as it is.
Use the Medium kit instead:

1. Optional: write `articles/medium/<slug>.yml` with a hook stat for the cover, a "by the numbers"
   card, a step diagram, captions and a pull quote. See `moving-two-years-of-events.yml`. Use only
   numbers that appear in the post.
2. Run `python scripts/medium_kit.py <slug>`. It writes PNGs to `articles/images/<slug>/`: the cover,
   the optional cards, and every table as an image. It also writes `articles/medium/<slug>.html`,
   which is git-ignored.
3. Add `cover: images/<slug>/cover.png` to the post's front matter, rebuild, then commit and push.
   Medium reads the images from the live site.
4. Open `articles/medium/<slug>.html` in Chrome. Select from the title to the end, copy it, and paste
   it into a new Medium story. Then set the canonical link under Story settings → Advanced.
5. Once the story is live, add its URL as `medium:` in the front matter and rebuild.

## Keeping sources private

List the files an article is based on in `articles/_sources/<slug>.yml`, not in the post front matter. That folder is git-ignored, so internal paths never go public.
