# Publishing it

Vercel serves the pages and the API, Neon keeps the database and Cloudflare R2 the files. All three on free plans and in
the European Union: [decision 6](adr/0006-where-it-runs.md) says why. The worker stays at home and only makes calls out.

## The first time

**1. Files, in Cloudflare.** Add R2 to the account and create a bucket called `dentro`. Under *Location*, choose *Specify
jurisdiction* and *European Union*: it cannot be changed later. In the bucket's settings, add this CORS policy with the
address of the site, so the pages can use the addresses that the API signs:

```json
[
  {
    "AllowedOrigins": ["https://the.site"],
    "AllowedMethods": ["GET", "PUT"],
    "AllowedHeaders": ["content-type"],
    "MaxAgeSeconds": 3600
  }
]
```

Then create an API token that can only read and write objects, and only in that bucket (*Object Read & Write*).

**2. Pages and API, in Vercel, with the database in Neon.** From any empty folder:

```bash
npx vercel login
npx vercel project create NAME
npx vercel link --yes --project NAME
npx vercel integration add neon --name dentro --prefix DENTRO --environment production \
  --meta region=fra1 --meta auth=false --billing-plan free_v3 --no-env-pull
npx vercel env pull addresses.env --environment production    # has DENTRO_DATABASE_URL. Delete it afterwards
```

The first time, Neon asks to accept its terms in the browser.

**3. Settings.** They go in `~/.config/dentro/production.env`, which only you should be able to read (`chmod 600`):

| Variable | |
| --- | --- |
| `DENTRO_SITE`, `DENTRO_PROJECT` | `https://the.site` and the project's name in Vercel |
| `DENTRO_DATABASE_URL` | from the step before. Only for the tables and the invites: the API gets its own |
| `DENTRO_S3_ENDPOINT` | `https://ACCOUNT.eu.r2.cloudflarestorage.com`, with the `eu` |
| `DENTRO_S3_BUCKET`, `DENTRO_S3_REGION` | `dentro` and `auto` |
| `DENTRO_S3_KEY`, `DENTRO_S3_SECRET` | from the R2 token |
| `DENTRO_SECRET`, `DENTRO_WORKER_TOKEN` | made up, 64 characters each: `openssl rand -hex 32` |

```bash
./deploy.sh settings
./deploy.sh
```

**4. Worker.** `DENTRO_API`, with the address of the site, and the same `DENTRO_WORKER_TOKEN` go in
`~/.config/dentro/worker.env`. [Its instructions](../services/worker/README.md) say how to start it with the computer.

**5. A limit for each visitor.** The free plan has one rule of this kind, and it guards the keys and the plan itself. The
second command shows what is about to change and asks for a confirmation:

```bash
npx vercel firewall rules add "API, per visitor" --project NAME --yes \
  --condition '{"type":"path","op":"pre","value":"/api/"}' --action rate_limit \
  --rate-limit-keys ip --rate-limit-window 600 --rate-limit-requests 600
npx vercel firewall publish --project NAME
```

## Every other time

```bash
./deploy.sh          # publishes what is in this folder, and checks that it answers
./deploy.sh check    # only checks
./admin.sh invite "neighbours" --days 30
e2e/published.sh     # the whole journey through the published site, with the usual worker stopped
```

Publish before starting a worker with a new version: it could send places that the pages do not know how to open yet.

The repository is not connected to Vercel, on purpose. It would publish every push, without waiting for the tests. And
what is published is not the repository: `deploy.sh` puts it together, prepares the database and checks the result.

Changing `DENTRO_SECRET` closes every place and every link. After changing any variable, `./deploy.sh settings` and then
`./deploy.sh`.
