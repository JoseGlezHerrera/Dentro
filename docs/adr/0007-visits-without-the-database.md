# 7. A visit needs neither the database nor most of the API

Date: 2026-12-31. Status: accepted, and published that day.

## Context

On the free plan the database goes to sleep after five minutes without use, and so does the API. With few visits, almost
every one is the first after a quiet while. Measured on the published site, from the desktop:

| | Asleep | Awake |
| --- | --- | --- |
| Inside the place, on a simulated 4G | 8.3 s | 4.8 s |
| The API answers a visit | 3.6 s | 0.2 s |
| The API answers without asking the database | 2.4 s | 0.2 s |
| Connecting to the database | 1.4 s | 0.3 s |

The goal is 8 s, and a phone draws later than a desktop. Keeping the database awake all month would spend about 180
compute hours, and the free plan has 100.

## Decision

**Each link leaves a door in the private storage, and a visit only reads that.** It is a small file with the title, the
scene and the date it ends. Its name is the digest of the link, the same one the database keeps, so a list of files
opens nothing.

- **Closing a link deletes the door first, and the row after.** If the storage fails, the link stays on the owner's list
  and they see an error. Nobody is told that something is closed while it is open.
- **Deleting a place closes its doors before anything else.**
- **The clean-up** takes away the doors of links that ended, and any that no link knows.

**Visits have a way in of their own, `door.py`, that only uses the standard library.** The rest of the API loads the
first time somebody asks for something else. On one core of the desktop, visits can start after 0.07 s instead of 0.6 s.

## Consequences

- **A first visit after a quiet while gets in after 5.2 s instead of 8.3 s**, on the same simulated 4G. The API answers
  it in 1.1 s instead of 3.8 s: the function itself still has to wake up.
- `door.py` signs its own requests to the storage. That is delicate code to have, so the tests compare it with what
  boto3 signs, and it can only read.
- Trying links at random no longer spends the database's hours.
- If the database were down, links would keep working, but their owners could not close them until it came back.
- The database still knows every link, so going back to the version before loses nothing.
