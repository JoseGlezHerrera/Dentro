# 6. Where it runs

Date: 2026-12-31. Status: accepted. [How to publish it](../deploy.md).

## Context

It has to cost nothing, leave the servers already in production alone and never open a port at home. Places hold the
inside of homes, so they should stay in the European Union.

## Options looked at

Limits as stated on each provider's own pages on 2026-12-31.

| Piece | Option | Free | The catch |
| --- | --- | --- | --- |
| API and pages | **Vercel Hobby** | 1,000,000 calls, 100 GB and 4 CPU hours a month | Every project in the account shares the limits. If they run out, you wait up to 30 days. Personal use only |
| | Render | one small service | Sleeps after 15 minutes, and takes about a minute to wake up |
| Database | **Neon** | 100 compute hours a month and 1 GB | Sleeps after 5 minutes without questions |
| | Render | 1 GB | Deleted after 30 days |
| Files | **Cloudflare R2** | 10 GB, and traffic is always free | Starting takes a checkout, which may ask for a card. Beyond 10 GB, $0.0185 per GB a month |
| | Backblaze B2 | 10 GB, without a card | Traffic is free up to three times what is stored. Videos are deleted at once, so little is stored |
| | Neon Object Storage | 5 GB, without a card, next to the database | **Deleting only hides the file**, and its pages do not say when it is really gone. 5 GB of traffic a month, and over it the database stops too |

## Decision

Vercel, Neon and R2. All three can keep things in the European Union: a function region in Vercel, Frankfurt in Neon and
the `eu` jurisdiction in R2. It has to be chosen when each one is created.

- **Videos and scenes never go through the API.** The browser and the worker talk to R2 with signed addresses. It has to
  be so, since Vercel takes 4.5 MB per call, and it also keeps traffic out of its 100 GB.
- **8 GB of places at most**, below the 10 free ones, and six places a day. The API refuses the rest and says why.
- **The doorbell** (see 3) lets the database sleep.
- Nothing ties the code to them. The API is a normal ASGI app, the database is PostgreSQL and the storage speaks S3.
  `local.sh` runs the same thing on one computer.

## What to keep in mind

- **R2 warns about spending, but does not stop it.** What stops it is Dentro, at 8 GB. The rest is far away: with six
  videos a day and a computer that is always on, it uses less than 3% of the free operations.

- **The portfolio is in the same Vercel account**, and both share its monthly limits. If Dentro used them up, the
  portfolio would stop too. A first visit takes 1.1 MB from Vercel, so 100 GB are about 80,000 visits a month. The worker
  asks for work every 30 seconds: a computer that is always on makes 86,000 of the 1,000,000 calls.
- **The first visit after a quiet while is slower.** It wakes up the function and the database. That may add a couple of
  seconds to the 5.9 s measured on a simulated 4G, and has to be measured on the published site.

## What the trial builds taught

Building it with Vercel's own tools, before publishing anything, changed four things.

- **Pages have to be ready before the build.** Vercel looks for them first, and what the build makes afterwards is left
  out without a warning. `deploy.sh` puts together one folder with only what is published.
- **One file for everything was tempting.** Vercel Services describes pages and API together, but counts the pages as
  traffic from the origin: 10 GB a month instead of 100.
- **Each address of the app is a page of its own.** Rewrites end up in the API, which would have to wake up to open an
  invitation.
- **R2 turns down an expired address without CORS headers**, and browsers show that as a cut. After four cuts in a row,
  the upload asks for a new address.
