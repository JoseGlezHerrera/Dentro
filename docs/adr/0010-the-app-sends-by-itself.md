# 10. The app sends by itself

Date: 2026-12-31. Status: accepted.

## Context

A recording of two minutes takes about 160 MB: four minutes or more on a slow line. Nobody holds a phone for that long.
In a browser, leaving the page stops the upload. The processing takes another quarter of an hour, and until now people
had to come back and look.

## Decision

**The pages are the same as on the web, and the app does what a page cannot.** Vue pages inside Capacitor, and Kotlin
for recording, sending and telling.

- **Sending is a job that Android runs**, of the kind it keeps for transfers a person has started (Android 14 and
  later; before that, an ordinary job with a network). It has a notification, it goes on with the app closed, and
  Android starts it again if it was cut short, even after restarting the phone. The protocol is the one of the web:
  the service says which parts are missing, and only those are sent.
- **The phone asks how the place is going** eight minutes after the upload and every four from then on, or every
  fifteen while the computer sleeps. The other way, a server that calls the phone, would mean Google's messaging
  service: one more company that knows about every place.
- **A recording only goes when its place is ready, or when somebody says so.** Of a workshop that has closed, there may
  be no other. If something fails, or the place is deleted before it was ready, the recording goes back to the form. A
  new one takes the place of the one just made, never of an older one: those wait for their turn. An answer that the app
  does not understand is asked again. People can also keep a copy in their gallery.
- **It asks before spending mobile data**, and can wait for a wifi.
- **The app talks to the service through Android** and not through the page, so the service does not have to let other
  origins in. Nothing changed on the server.

WorkManager, the usual library for this, has no jobs of that kind yet, so this uses Android's own scheduler.

## Consequences

- The keys of the places are on the phone, where no other app can read them. They move to a new phone, and only leave
  for a backup in the cloud if it is encrypted. Recordings never do.
- Entering a place opens the browser, the same one that whoever gets the link will use. A page from outside inside the
  app would be able to use the camera and the keys.
- News can be up to four minutes late, and later still if the phone is saving battery.
- The app that is handed out takes 1.6 MB. The web pages grew from 47 to 51 kB, compressed, with the words and the
  questions they share with it. What talks to Android is not downloaded there, and whoever opens a place gets another
  page, which did not change.
