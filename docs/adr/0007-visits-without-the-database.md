# 7. A visit does not need the database

Date: 2026-12-31. Status: proposed. Tested, not published yet.

## Context

On the free plan the database goes to sleep after five minutes without use, and so does the API. With few visits, almost
every one is the first after a quiet while. Measured on the published site, from the desktop:

| | Asleep | Awake |
| --- | --- | --- |
| The API answers a visit | 3.6 s | 0.2 s |
| The API answers without asking the database | 2.4 s | 0.2 s |
| Connecting to the database | 1.4 s | 0.3 s |

Keeping the database awake all month would spend about 180 compute hours, and the free plan has 100.

## Decision

**Each link leaves a door in the private storage, and a visit only reads that.** It is a small file with the title, the
scene and the date it ends. Its name is the digest of the link, the same one the database keeps, so a list of files
opens nothing.

- **Closing a link deletes the door first, and the row after.** If the storage fails, the link stays on the owner's list
  and they see an error. Nobody is told that something is closed while it is open.
- **Deleting a place closes its doors before anything else.**
- **The clean-up** takes away the doors of links that ended, and any that no link knows.

## Consequences

- A first visit after a quiet while waits about a second less. The API itself still has to wake up. While the worker
  asks for work, every 30 seconds, it should stay awake.
- Trying links at random no longer spends the database's hours.
- If the database were down, links would keep working, but their owners could not close them until it came back.
- The database still knows every link, so going back to the version before loses nothing.
