# API

Keeps the places, the queue and the links. Videos and scenes never go through it: the pages and the worker talk to the
storage with addresses it signs.

It needs PostgreSQL and a storage that speaks S3. `./local.sh` in the root of the repository starts everything. These are
the variables it reads:

| Variable | |
| --- | --- |
| `DENTRO_DATABASE_URL` | `postgresql://...` |
| `DENTRO_SECRET` | 32 characters or more. Changing it closes every place and every link |
| `DENTRO_WORKER_TOKEN` | 32 characters or more, the same as in the worker |
| `DENTRO_S3_ENDPOINT`, `_BUCKET`, `_KEY`, `_SECRET`, `_REGION` | the storage |
| `DENTRO_STATIC` | folder with the built pages, if the API serves them |

`dentro_api/settings.py` has the limits of the beta and their defaults.

```bash
cd services/api
uv run alembic upgrade head                                            # creates or updates the tables
uv run python -m dentro_api.admin prepare-storage https://the.site     # creates the bucket and lets the pages use it
uv run python -m dentro_api.admin invite "neighbours" --days 30        # prints a code, only once
uv run python -m dentro_api.admin list
uv run python -m dentro_api.admin revoke ID
```

An invite can also be sent as a link, with the code after the `#`: `https://the.site/nuevo#CODE`. For the published site,
`../../admin.sh` does all of this with its settings. `index.py` and `dentro_api/vercel.py` are only for
[publishing it on Vercel](../../docs/deploy.md).

`./test.sh` runs every check against a real PostgreSQL and a real storage that last as long as the script.
