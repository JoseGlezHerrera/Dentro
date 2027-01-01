# Threat model

What Dentro protects, from whom, and what it does not solve. Reviewed on 2026-12-31, with phase 2.

## What matters

1. **The inside of people's homes**, their faces and the things they own. Later on, their voices.
2. **The computer that processes the videos**, which is somebody's personal desktop.
3. **The keys**: the server's secret, the worker's token, and each place's owner key.

## Who could try

- **Somebody with an old or stolen link**, who wants to see a place that was not for them.
- **Somebody with an invite**, who sends a file made to break the decoder, or too many of them.
- **Somebody on the internet** who tries addresses, or finds the storage.
- **Somebody who gets a copy of the database.**

## What stops them

| Threat | Defence | Checked by |
| --- | --- | --- |
| Guessing a link | 128 random bits, and the same answer for wrong, closed and expired | `test_sharing.py` |
| A link that got around | Its owner closes it, or it ends on its date. Scene addresses last 10 minutes | `test_sharing.py`, `e2e/journey.ts` |
| Search engines | `noindex` in headers and pages, and `robots.txt` | `test_pages.py` |
| Keys in logs or in the `Referer` | They go after the `#` and in a header, never in an address | `pages.test.ts`, `place.test.ts` |
| A copy of the database | It holds digests. Without the server's secret it opens nothing | `test_sharing.py` |
| A list of the files | Each link has a file named after its digest, which does not open it either | `test_sharing.py` |
| A video made to take over the computer | Containers without network or privileges, and a decoder with almost nothing in it | `test_pipeline.py` |
| A video made to use everything up | Limits on size, length, memory, processors and time | `test_pipeline.py`, `test_upload.py` |
| Sending more than was agreed | The exact size of each part is signed | `test_upload.py` |
| Filling the queue or the storage | Invites, daily limits and 8 GB in total, counted one at a time | `test_upload.py` |
| Getting in through the worker | It only makes outgoing calls, and there is no open port | the design |
| A stolen worker token | It can take jobs, see those videos and answer with a false scene. It cannot list places, or open finished ones | the design |
| A script slipped into a page | A strict content policy, and Vue escapes titles | `test_pages.py`, `e2e/journey.ts` |

And on the phone, with the Android app:

| Threat | Defence | Checked by |
| --- | --- | --- |
| Another app looking at the recordings or the keys | They are in the app's own folder. Nothing goes to the gallery unless the person asks | the design |
| A backup that takes them somewhere else | Recordings never leave. Keys go to the person's new phone, and to the cloud only if it is encrypted | `what_leaves_the_phone.xml` |
| Keys in the phone's log | What the pages and the app tell each other is not logged | `e2e/app.ts` |
| A page from outside using the camera or the keys | The app only shows its own pages. Any other address opens in the browser | the design |
| A page asking for a file that is not a recording | Only what is in the folder of recordings can be sent, copied or deleted | `RecordingsTest.kt` |
| Losing the only recording of a place | It goes when the place is ready or somebody says so, and an answer that is not the service's does not count | `RecordingsTest.kt`, `UploadTest.kt`, `e2e/app.ts` |
| Hearing or locating people without telling them | The app has no permission for the microphone or the location | `AndroidManifest.xml` |
| A plan of somebody's home left behind | Where the phone has been and how far things are stay in memory while it records. Only the version for developers writes them, in the app's own folder | `Trace.kt` |
| A service that sends the key somewhere else | The upload does not follow redirections | `UploadTest.kt` |

## Deleting

- **The video** goes from the computer when the pictures are out, and from the storage when the job ends, well or badly.
- **A place** goes at once: first its links, then its files, then its row. If a link cannot be closed, nothing is said
  to be deleted. If the storage fails after that, the clean-up insists until it is done. `e2e/journey.ts` lists the
  storage afterwards and finds nothing.
- **On the computer**, the folder of a place goes when its job ends. If the owner deletes it before, it goes the next
  time the worker asks.
- **An upload nobody finished** goes after a day.
- **On the phone**, the recording goes when the place is ready. If something fails, or the place is deleted before it was
  ready, the recording stays: the app says so, and offers to delete it. A copy in the gallery is theirs.
- The clean-up runs when the worker asks for work. While that computer is off, what was left half done waits.

## What it does not solve

- **Whoever can see a place can keep it.** A picture of the screen is enough. The page says so before sharing.
- **The person who runs Dentro can see the videos** while they are processed. The page says so before the upload.
- **The storage provider could read the files.** They are encrypted on their way and on its disks, but not end to end.
- **The history of the database** kept by its provider holds titles and digests for up to 6 hours after a deletion.
- **If the database were down**, links would keep working and nobody could close them until it came back.
- **A flaw in the Linux kernel** could let something out of a container.
- **Whoever has the phone, unlocked, has the places on it.** The app does not ask for a password of its own.
- **Whether somebody had permission to record a place.** The form asks, and that is all it can do.
- **Voices** arrive in phase 3 and will need their own review.
