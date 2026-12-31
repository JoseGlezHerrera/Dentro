# 5. Keys and links instead of accounts

Date: 2026-12-31. Status: accepted.

## Context

Whoever gets a link must be able to walk in without signing up. Whoever records a place needs to come back, share it and
delete it. An account would mean asking for an email address, keeping it and sending mail.

## Decision

**A place has one owner key, and a link for each time it is shared.**

| | Owner key | Link |
| --- | --- | --- |
| Opens | everything, deletion included | only the scene |
| Randomness | 256 bits | 128 bits |
| Kept in the database | a digest | a digest |
| Ends | when the place is deleted | when its owner closes it, or on its date |

- **The database alone opens nothing.** It holds HMAC digests made with a secret that is not in it. A link can still be
  shown again to its owner, because it is derived from its id and that same secret.
- **Keys go after the `#`.** Browsers never send that part of an address, so keys stay out of server logs, of the
  storage and of the `Referer` header. Pages send them to the API in a header.
- **A wrong, closed or expired link all get the same answer.**
- **The scene itself is private.** Each visit gets addresses that work for ten minutes.

**A closed beta.** An invite code allows a number of places a day, and there is a limit for everybody together. The code
can travel in the address too: `/nuevo#CODE`.

## Consequences

- Losing the key means losing the place. The page says so and offers to copy it, and the browser remembers it.
- Whoever gets the owner key can delete the place. The page calls it a key for that reason.
- Closing a link does not throw out who is already in, for ten minutes at most. Nor can it take back what somebody saved.
- Changing the server's secret closes every link and every place at once.
