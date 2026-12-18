---
title: "Moving two years of customer events between platforms without losing one"
date: 2026-12-09
summary: "How I moved Waffarha's engagement history from MoEngage to CleverTap: a backup tool that checks every day against the source's own count, a mapping check run event by event, and a read-back that proves the data landed exactly as sent."
tags: [Data Engineering, Data Quality, Migration]
cover: images/moving-two-years-of-events/cover.png
medium: https://eng-zakaria.medium.com/moving-two-years-of-customer-events-between-platforms-without-losing-one-08ec30fea824
draft: false
---

Evidence: production data, Waffarha. The migration is verified end to end on CleverTap's test project;
the backups and the daily ClickHouse load are running. [Case study](../projects/engagement-migration.html).

Waffarha moved its customer-engagement platform, the system that records what people do in the app
and sends them push, email and in-app messages, from MoEngage to CleverTap. The new platform was easy to
switch on. The hard part was the history: two years of views, searches, carts, orders and payments that
the recommender, the analysts and the marketing team all depend on.

This post covers the three things that made the move trustworthy. Each check compares against the
source system's own numbers, nothing is ever written back to the source, and nothing counts as done
until it has been read back from the target.

## The problem: most of the history wasn't in a file

The first job was to measure what there was. MoEngage's analytics API still answered daily counts going
back to November 2024: **4.07B events across 221 event types**. Our raw export, newline-delimited JSON
files on Google Cloud Storage, covered only February to September 2026 and had a three-week gap. Set
against the daily counts, the files held about **35%** of the history.

Three more findings shaped the plan:

- **The files were mostly not about customers.** In one sample hour of 1.41M lines, 93% were campaign
  delivery events (notification received, sent, and so on). Customer actions were 6.6%.
- **There was no backfill.** The export only sends events created after it was switched on.
- **The history was shrinking.** The analytics window rolls forward, so the oldest day becomes
  unavailable every day. Any day not saved soon was gone.

So the plan had two paths: convert what was already in files, and pull the rest out through the
analytics API while it still existed.

## Piece 1: a backup tool that checks itself

The analytics API doesn't return raw events. It returns **daily counts grouped by up to four fields**.
That is enough to rebuild what matters: group `successful_order` by order ID, device, offer and amount,
and every order comes back as its own row.

I built the MoEngage Saver, a small read-only Windows app that saves one month at a time to disk and,
optionally, to Google Cloud. You pick a month and the data sets you want, then press Start. You can pause
and resume it whenever you like. Background runs get their own status window, because a full month of
offer views takes about three hours.

Three of the API's limits needed engineering around:

| Limit | What breaks | What the Saver does |
|---|---|---|
| At most 10,000 rows per query | A busy day of offer views is silently cut short | Split the day into non-overlapping groups by the first characters of the device ID, so daily totals are still a plain sum |
| Number fields read as text | MoEngage **silently drops** the events whose value doesn't parse | Request order IDs and amounts as numbers, always |
| No time finer than the hour | Order times are lost | Pull each order's own placement time as a field, joined back by order ID |

The second row is the one I'd warn anyone about. Nothing fails. You just get fewer rows, and the only way
to notice is to compare against an independent count.

That comparison is built in. After each month, the Saver asks MoEngage for its own daily total of every
event and compares it with the rows it saved:

```python
# For each saved day: add up the `count` column, then compare with MoEngage's own daily total.
saved = sum(float(row[-1]) for row in day_rows)
source = moengage_daily_total[day]
ok = abs(saved - source) <= max(2, 0.005 * source)   # within 0.5%, or 2 events on a quiet day
```

A failed day is listed by name, not hidden inside a monthly total. You delete that day's file and press
Start again.

!!! note "Parallelism is a property of the source, not the client"
    Eight parallel queries pulled a month in about three hours; sixteen was about 1.6x faster with no
    errors. What matters is the total number of queries hitting MoEngage at once. Adding more PCs or
    accounts doesn't raise that limit.

## Piece 2: convert, then prove it, event by event

Copying the data isn't enough. It has to look native in CleverTap, so dashboards, segments and
campaigns built there treat old and new events the same way. That means CleverTap's event names from the
tracking plan, a `Charged` event for every payment (CleverTap's revenue event), and no duplicates.

The converter maps every MoEngage event name through the tracking sheet, joins devices to users, and
adds the `Charged` events. Before anything was uploaded, I checked it the way an auditor would, against
5.07M raw events from six different months:

- **Mapping, name by name.** 147 event names appeared. 63 migrate under the sheet's CleverTap name,
  each user event written exactly once. 42 that the sheet drops write nothing. That's **105 behaving as
  specified, 0 mismatches**. The remaining 42 are MoEngage's own system and campaign events (4.17M of
  them), which the sheet doesn't cover and which are left out on purpose.
- **Payments stay whole.** 100% of orders and bill payments carry their amount, and every payment has
  its `Charged`.
- **No duplicate revenue.** Across 276,369 `Charged` events from every output there were **0
  duplicates**, but only after the dedup key included the country. The same order ID can exist in two
  countries, and without the country in the key, real orders would have been merged.

## Piece 3: it isn't migrated until you read it back

A `200 OK` from an upload API means "received", not "stored as you meant it". So every test upload was
followed by pulling the same records back out of CleverTap and comparing them field by field.

- A dry run, then a real upload of **23,568 records and 7,400 profiles: 0 rejected**.
- Events dated as far back as November 2024 were accepted. Back-dated data is a common reason imports get
  refused.
- Read-back: **1,917 of 1,917** records in the check window came back with every property identical.

Timing mattered. Ten minutes after the upload, 41 records were still processing; after about thirty
minutes, all were there. In a separate Saver sample, 3 of 2,483 records were accepted but never stored,
and all 3 arrived when sent again. Without the read-back, those would have been silent losses. So the
read-back tool re-sends anything missing, and the uploader is safe to re-run after a crash.

## After the move: keep the new platform queryable

Once events flow into CleverTap, the team still needs them next to the rest of the warehouse. A small
daily pipeline copies everything CleverTap's included REST API exposes into ClickHouse: events, profile
snapshots, message reports, campaigns and the event schema. No paid export is involved.

```sql
-- Abridged: the real table also keeps device, platform, session and profile columns.
CREATE TABLE IF NOT EXISTS events
(
    event_day   Date,                         -- Cairo day of ts
    event_name  LowCardinality(String),
    ts          DateTime('Africa/Cairo'),
    identity    String,
    country     LowCardinality(String),
    props       Map(String, String),          -- every event property, values as text
    event_props String CODEC(ZSTD(3)),        -- the same properties as JSON, original types
    raw         String CODEC(ZSTD(3)),        -- the full API record, kept for replays
    pulled_at   DateTime('UTC')
)
ENGINE = MergeTree
PARTITION BY event_day
ORDER BY (event_name, event_day, identity, ts);
```

The same habits carry over. A `load_log` table records CleverTap's own count for every event and day
next to the rows pulled and the rows stored. The event list is read from the daily schema snapshot, so a
new event is picked up without a code change. Each run also reloads the day before yesterday, because
events reach CleverTap 10 to 30 minutes late.

!!! warning "The bug that partitioning invited"
    Reloads replace a whole day's partition. A run limited to a few events once replaced each day with a
    stage holding only those events, and every other event's rows for those days disappeared: 1,894 rows on
    the test project. The fix copies the untouched events into the stage before the swap. The `load_log`
    is what made the loss visible.

## What I'd keep

- **Compare against the source's own numbers.** A total you computed yourself can only agree with itself.
- **Name the failed day.** A pass rate hides the day you need to re-pull.
- **Read back before you call it done.** "Accepted" and "stored" are different claims.
- **Read-only by default.** None of these tools can change or delete anything in either platform, and
  that made it safe to run them in the background for days.

## What's next

The same checks now have to run at full size on the live project: every month the Saver has backed up,
reconciled again after conversion and read back after upload. The history it recovered has already been
used. Carts and orders from the backups went into the retrained
[recommender](../projects/waffarha-recommender.html), which now learns from 2.84M users' history.

---

*Planning a platform migration of your own? I'm happy to compare notes on reconciliation.
[Get in touch](../index.html#contact).*
