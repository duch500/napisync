# Changelog

## Napisync 1.3.0

**Does the library have to be scanned again? No.** All results stay as they are, whichever engine you choose.

- TinyASR, a speech recognizer from Telegram, can do the checking instead of Whisper: Settings > Whisper > Engine for checking. Whisper stays the default
- Tried on 50 films and episodes: a check of five spots took about 25 s instead of about 210 s, whole films were heard several times faster, with about 125 MB of memory instead of about 1 GB, and more lines fell into place. Subtitles for another video were turned down as often as with Whisper
- TinyASR knows English, Spanish, Italian, Portuguese, Polish, Czech and Slovak. Other languages, writing subtitles and translating stay with Whisper. When it hears too few words in a part of a film, Whisper `small` listens to that part again

[All changes in the code since 1.2.1](https://github.com/duch500/napisync/compare/v1.2.1...v1.3.0)

**The update:** the database stays the same and there are no new variables in `.env`. The image is about 85 MB bigger, and building it downloads TinyASR from GitHub (a pinned version, checked against its checksums). The image for NVIDIA cards has no TinyASR. To go back, start 1.2.1 again.

## Napisync 1.2.1

**Does the library have to be scanned again? No.** All results stay as they are, and nothing is read from the disk again.

- Comparing a whole video with its subtitles takes about a third of the processor time it did, with exactly the same results
- A film or an episode that was renamed, replaced or added again: Napisync asks Sonarr or Radarr where the file is now, instead of only saying that it can't see it. A film added again in Radarr stays monitored, or not monitored, as it was
- “Is this another film?”: the page of a film says so when the video is much shorter or longer than Radarr says the film is. It's noted once in Activity, too. Nothing is changed by itself
- Small differences: when nothing is as close as the slider says, the page tells you, instead of showing an empty frame
- The time left is no longer shown twice on the page of a film
- Less memory: what a job used is given back when it ends (from Subarr 0.19.1), and comparing a whole video needs about a quarter of what it did

[All changes in the code since 1.2.0](https://github.com/duch500/napisync/compare/v1.2.0...v1.2.1)

**The update:** the database stays the same and there are no new variables in `.env`. To go back, start 1.2.0 again.

## Napisync 1.2.0

**Does the library have to be scanned again? No.** Good results stay as they are. After the update only the doubtful ones are measured once more, and videos with a doubtful result are read from the disk once.

In short, compared with 1.1.0:

- When a few clips aren't enough, Napisync listens to the whole video and compares every line
- It corrects what it couldn't before: many parts, another speed and another cut at once, and lines that are each off by their own amount
- An automatic mode for doubtful results, off until you turn it on
- A slider to accept many small differences at once
- Good subtitles can be guarded: Napisync notices when another program swaps them
- Searches in Bazarr that wait for a resting provider can be repeated when you want

On the author's own library of about 800 videos, “Needs review” went from 137 to 4 in two days.

[All changes in the code since 1.1.0](https://github.com/duch500/napisync/compare/v1.1.0...v1.2.0)

**Before the update:** make a copy of the data folder. The database gets a new table, after a copy of it is made. Version 1.1 can't open the new one: to go back, put the copy from `backups` back as well. No new variables in `.env`. The image is about 150 MB bigger, because it has a second speech model.

Listening to the whole video:

- Runs only for “Needs review”, “Out of sync” and “Can't be fixed” in monitored titles, after all checks and in the working hours. Good results are never touched. Anime is left out
- The video is read from the disk once. What was heard is kept, so other subtitles for the same video, or a later version of Napisync, need no more reading. An interrupted job goes on where it stopped
- A correction is worked out from every other line and tried on the rest. It counts only when enough of those land in their place
- Finds any number of parts, a different speed and a different cut at the same time, and subtitles whose lines are each off by their own amount
- Lines from scenes the video doesn't have stay in the file, but aren't shown
- Translations are compared with the corrected subtitles in the language of the film, or with the rhythm of speech
- Says so when the subtitles belong to something else, when hardly anything is said in the video, or when a file has subtitles for more than one episode
- Can be switched off: “Listen to the whole video when in doubt”

Automatic mode:

- “Settle doubtful ones without asking” saves what listening to the whole video has found. What can't be corrected goes to Bazarr, if you let Napisync look there, and only then to “Needs review”. Every change has a copy and can be undone
- When Bazarr has nothing that fits, the file is left alone for a week instead of being measured with every scan

Checking and fixing:

- Subtitles with a wrong speed that were also made for another cut can be corrected, by comparing with good ones in another language
- Good subtitles aren't bent to fit bad ones you approved: the words that were heard have a say
- Big videos are read to their end

“Needs review” and “Out of sync”:

- A slider: how far off may subtitles be? The list shows those that fit, and one button accepts them all. “Take them back” undoes it. The files don't change
- When two languages wait, a link says which one to rate first

Guarding good subtitles:

- “Guard” keeps a copy and notices when another program changes or deletes the file. One click brings the good ones back. Rating subtitles as matching guards them, too

Bazarr:

- “Ask again now” and “Keep asking” for searches that wait for a resting provider
- While a search waits, the result and “Fix” stay
- The list of other subtitles says which were tried before, and which were made for the same source as the video
- After a download Napisync says when the text is the same as before

Tasks:

- The estimate also covers listening to whole videos, from the first one on

## Napisync 1.1.0

In short, compared with 1.0.1:

- Much less waiting: files that haven't changed aren't measured again, and a single click goes before big orders
- Choose episodes and seasons, then check or fix only those; or fix one language only
- A manual of every button and setting, in the program and [on GitHub](docs/MANUAL.md)
- The language of CC in the picture, and “Ignore the CC”
- Clearer about Bazarr: who translates, what is missing there, and when it has changed a file meanwhile

[All changes in the code since 1.0.1](https://github.com/duch500/napisync/compare/v1.0.1...v1.1.0)

**Before the update:** make a copy of the data folder. The database gets two new columns, after a copy of it is made. Version 1.0 can't open the new one: to go back, put the copy from `backups` back as well. No new variables in `.env`.

Queue:

- A click on one episode or film goes before big orders (a season, a whole title, “Fix the certain ones”). Until now it waited behind all of them. The job that is running isn't interrupted
- Clicking an episode that already waits in a big order moves it to the front. It isn't measured twice
- “First” next to a title or a season on Tasks, and on the title's page, puts it before the other big orders
- Checks that were waiting go on after a restart. Fixes, downloads, translations and cutting CC don't start again on their own

Checking and fixing:

- “Check everything” and “Check the whole season” leave out files that haven't changed since they were measured. “Check from scratch” measures them all. The first check after this update still measures everything. “Check” at a single file always measures
- When only the subtitles in one language have changed, those in the original language aren't listened to again. The others are listened to and compared with them, as before
- “Fix” goes by the last measurement if nothing has changed since. The correction is still confirmed by listening at other spots
- Fixing one language no longer measures again, and questions, what was fixed in the other one before
- When the original language isn't on your list, but its subtitles are there, Napisync listens to them all the same and compares the others with them. That makes results certain that weren't before. Those subtitles get no result and are never changed
- “Fix the certain ones” can do one language only. When more than one has certain ones, the button of a season, of a title and of a selection in the library opens a list: all languages, or one of them, each with its number of files. The other languages stay as they are, also when automatic fixing is on
- When subtitles have the same times as those in another language and only they are fixed, the sound is asked about the correction. Until now, “Fix” at such a file compared the two languages with each other, which always agreed
- “Select” on the page of a series: choose single episodes or whole seasons, then “Check the selected” or “Fix the selected”. Checking leaves out what hasn't changed. Fixing measures the episodes that haven't been measured yet, corrects what is certainly out of sync and leaves the doubtful ones for you

CC in the picture:

- The page of a title names the language of the captions, told by their words. Nothing is cut by language: “Cut CC” still takes out all of it
- “Ignore the CC” for videos where they don't bother you: they leave the filter, the weekly report and “Cut CC” for many files. “Stop ignoring” brings them back, and another video in the same place is looked at anew

Bazarr:

- “Translate from English” says who will translate: Google Translate, Gemini or Lingarr, whichever is chosen in Bazarr. When Gemini has no key there, or Lingarr no address, a window says where to set it and nothing is ordered. Napisync doesn't keep the key, or ask for it
- When another program changes the subtitles while Napisync is replacing them (Bazarr correcting the times by itself, for example), the page says so and the file waits to be checked. Until now it said that the subtitles stayed as they were
- “Last attempt” goes away once the subtitles have been fixed
- When Bazarr has nothing better, subtitles that were only out of sync or in doubt go back to that state and can still be fixed. Until now they became “Can't be fixed”
- “Look in Bazarr” for a season takes only the languages that have no subtitles or can't be fixed. Until now it replaced those that were only out of sync as well

Settings:

- A subtitle file with no language in its name counts for the first language on your list only. Until now every language could get its result from the same file
- “Skip the start and the end” set to 0 means 0. Until now it worked like 120

Title pages:

- “Out of sync” next to a season counts all episodes with subtitles out of sync in a language you check. Until now it left out those that “Fix the certain ones” doesn't take, so it could disappear while some were still off

Help:

- A manual in the program, under “Help” in the menu: every button and every setting in plain words, in English and Polish, with a search box. It needs no internet
- A small “?” next to every setting opens its description. “What do these buttons do?” on the pages of titles, reviews, tasks, history and settings leads to the right chapter
- The same manual to read on GitHub: `docs/MANUAL.md` and `docs/INSTRUKCJA.md`

Other:

- A link to GitHub Sponsors in Settings, next to the author. Nothing in the program asks for money or is paid

## Napisync 1.0.1

No change of the database, no new variables in `.env`.

Fixing:

- A good fix is refused less often. When one of the five spots listened to after a fix is beyond the limit, Napisync listens to five more and judges all of them together; at most one in five may be off. The limits themselves (0.3 s late, 0.7 s early) are the same
- A fix that doesn't check out leaves the file “Out of sync” and says why. Until now it became “Can't be fixed”, which sent you to Bazarr for other subtitles although only the times were in doubt. “Fix the certain ones” leaves such files out, “Fix” at the file tries again. Files marked like that by 1.0.0 go back to “Out of sync” once, after the update

Bazarr:

- Human translations that don't fit in the day's limit of downloads wait on a list and go on the next day, also after a restart. Until now they counted as not found. Tasks shows how many wait, and you can take them off the list
- Translations that are only partly done go first
- “Look in Bazarr” for a title that isn't monitored isn't dropped any more when it has to wait for the next day
- The limit is checked before the film is read, so sleeping disks stay asleep
- When a provider in Bazarr is resting (its own limit is used up), “nothing found” isn't taken for an answer: Napisync asks again the next day
- When Bazarr doesn't answer, the order waits an hour instead of counting as not found

## Napisync 1.0.0

Before this version the project audited itself, with the help of AI, in several rounds; nobody from outside has audited it. No change of the database, no new variables in `.env`.

Measuring:

- With subtitles in a second language that are in sync, all the lines are compared, from the first to the last. When only a part is off, for example one scene or the first few minutes, the file goes to “Needs review”, and the page says where, and which language it is, when the sound tells. Until now a few good spots could outvote such a part, even one that the audio had heard
- When a longer part of the file belongs to another film, the file goes to “Needs review”. Until now it could count as in sync, because the rest was right
- Subtitles made for 25 fps are recognised in films longer than about an hour and a half. Until now they were taken for another film's
- A single spot with several lines that plainly say “off” is no longer treated as noise
- Before a fix is approved, the beginning and the end of the film are listened to as well
- “Fix the certain ones” leaves out files where some part couldn't be compared at all
- One jump is no longer taken for a slow drift, and a plain shift in a very short episode is recognised as one

Files:

- After an older copy of the database was put back, new changes could overwrite the originals kept by earlier ones. Now every change has a number and a folder of its own
- “Undo” finds subtitles and films that Sonarr or Radarr has renamed since. When the film is another release by now, nothing is changed
- Files that came through Bazarr and were rejected are kept for 30 days in `rejected`, in case one of them was yours, saved at the same moment
- A UTF-8 file with a damaged character is left alone. Until now its other letters could be spoiled
- Positions on the screen in SRT files, and the times of single words in VTT files, move together with the lines

Stability:

- The queue goes on by itself after a full disk or a locked database, and the health check says when it can't
- When Sonarr is down, Radarr's films are still checked, and the other way round
- When ffmpeg can't read the sound, the page says so, and the next scan tries again. Until now it looked like a result
- ffmpeg or Whisper that hangs is stopped after a while, and at once with “Stop”
- Connections that never finish a request are let go, and stopping the container takes seconds

Clicks and messages:

- “Ignore” also takes the file off the “To apply” list
- Cancelling a search in Bazarr brings back the result from before it
- Buttons for many files count every language. Until now a missing language could be left out when another one was out of sync
- Clicking twice no longer downloads or translates twice
- “Monitor” looks again at files that were only reported on before
- Clearer texts, and no more Polish words on the English pages

Login:

- Where the local network needs no login, changing who gets in, or making an API key, needs the password
- An API key from `.env` is never sent to an address changed on the page. Change the address in `.env`, too
- Wrong passwords of others at the same address no longer lock out somebody logged in with “Basic”

Installing:

- The README gives the minimum and recommended hardware. A computer with one core needs two settings in `.env`
- Only finished versions become `latest`

## Napisync 0.9.5

No change of the database, no new variables in `.env`.

- “How long it will take” in one place: at the top of a series, and on Tasks for everything in the queue. It shows the whole title, its seasons and, after unfolding, each episode
- Subtitles with exactly the same times as others whose words were heard get exactly the same result. Until now a translation could count as in sync while the original it was made from was off, or stay undecided
- When many lines of a translation were left in English, the page says so clearly next to the file and lists such episodes at the top of the season
- “Cancelled by you” disappears as soon as the next check of that file starts

## Napisync 0.9.4

The rest of the fixes after the review of the code. No change of the database, no new variables in `.env`.

Files:

- Napisync doesn't write or delete through symbolic links that somebody put in place of its temporary files or its backup folder. The folder of a movie that is a link itself works as before
- A path from Sonarr or Radarr can't lead out of the mapped folder, and nothing is saved in Napisync's own folders or those of the system
- A subtitle file that somebody saves in the very moment Napisync makes one with the same name isn't overwritten (on a disk without hardlinks a tiny gap remains)
- Subtitles with tens of thousands of lines no longer keep the program busy for minutes. More than 100,000 lines are refused. Something that isn't an ordinary file is never read as subtitles
- With several movies in one folder, `Alien - Covenant.en.srt` is no longer taken for the subtitles of `Alien.mkv` when `Alien - Covenant.mkv` is there too
- When Sonarr or Radarr is set up again and its numbers mean other titles, Napisync asks first, because it may also be a wrong address. After you confirm, it forgets the old results and doesn't monitor what you didn't choose. Earlier changes can still be undone

Connections and login:

- Testing a connection no longer holds up all the other pages
- Requests and the answers of other programs have a size limit
- A password written into the address of a service isn't shown in the log or in History
- Settings say what the “External” login means
- The addresses for Dubbarr answer only when Dubbarr is set up

ffmpeg, Whisper and the image:

- ffmpeg opens only files, doesn't get the API keys, and what it says has a limit
- Whisper's models are fetched in exact versions, and only when they aren't there. Whisper's process doesn't get the API keys
- Clips, covers and kept texts leave at least 300 MB free on the disk with Napisync's data
- The image is built from exact versions of all libraries, with checksums. The published image is built again every week, to get the fixes of ffmpeg and Debian, and a new version is published only after the tests

## Napisync 0.9.3

How long it will take. No change of the database, no new variables in `.env`.

- Tasks show when the whole queue will be done. The page of a series shows it for the series, each season and each episode, with how many are left ("12 of 24 to go")
- The forecast goes by how long the last 50 jobs of each kind took, separately for movies and series and for a dry run. The first three jobs after the update are needed to learn that. It counts what waits before in the queue and the working hours, and it says so when background work is paused or the library doesn't answer
- Measurement details no longer say things like "72 of 71 line starts together". The results were right

## Napisync 0.9.2

More reliable measuring, after a scan of a whole series (279 episodes). No change of the database, no new variables in `.env`.

**Check your titles again after the update:** results from older versions stay as they are, but aren't fixed many at once.

- When the result isn't clear, Napisync listens at five to ten more places and reads all matched lines together. It tells a slow drift (24 → 23.976 fps), another cut and plain noise apart much better. Such files take longer to check
- Words heard in one language are the reference for the others. Subtitles translated from English have the same times, so they no longer count as proof that the English ones fit. The other way round, English that's off tells by how much the translation is off
- Subtitles line for line the same as those in another language, only shifted, are compared correctly. Until now this comparison was silently skipped
- “Fix the certain ones” corrects only what words were heard for. The others are counted, for you to look at one by one. The server keeps to this rule, not just the page
- An unclear measurement never sends for a replacement on its own: it's yours to judge
- A drift or a cut seen in one part of the film only, or no bigger than the measuring error, is no longer offered as a fix
- An audio track without a language is used for all subtitles once its words show that it's the original
- “In sync at most spots” says which spot is beyond the limit, and what the limit is
- Machine translations are recognised by their signature or by Bazarr's history. “Look for a human translation” asks Bazarr for subtitles written by people, measures them and corrects their timing. If none fits, the translation stays
- When another file in the same language is in sync, Napisync offers to use that one, not to put it aside

## Napisync 0.9.1

Fixes after a review of the code: no file gets lost, and logging in is stricter. The structure of the database doesn't change. One new, optional variable in `.env`: `NAPISYNC_LOCAL_NAMES`.

**After the update you have to log in again, once.**

Files:

- Downloads from Bazarr: a subtitle file you save yourself in the meantime is never deleted or taken for Bazarr's. When it has to give way, a copy stays and the change can be undone
- An error during saving no longer removes the copy before the old version is surely back in place
- “Delete all backups” waits its turn in the queue, deletes only files made by Napisync, and keeps the entry in History for a copy it couldn't delete
- Before an original movie is put back or deleted, Napisync checks that the other file is whole
- Paths are mapped on their own only when no title from a folder can be seen and at least two titles agree (or the only one, if there is just one). A mapping that leads away from folders that are in place is reported in “Activity”, not changed
- A file that says it's longer than a day isn't measured. A file that brought Napisync down twice waits until you press “Check”

Login and settings:

- Changing the account needs the present password and logs out other browsers. Logging out also logs out every browser
- With login required only “Outside the local network”, no login is needed only under an IP address, a local name (`nas`, `nas.lan`) and the names entered in Settings → Security → “Names of the server”. Under other names Napisync asks for the password. The same names are needed to create the first account
- A saved API key is only used with the address it was saved with. After changing the server or the port, enter the key again. An address that's removed takes its key along
- Settings are saved as a whole: if one field is wrong, nothing is saved
- The data folder can be opened only by the user Napisync runs as
- Newer minimum versions of the libraries

## Napisync 0.9.0

The first public version. From here on this list is in English; older entries are in Polish.

No change of the database, no new variables in `.env`.

- A ready image on GitHub: `ghcr.io/duch500/napisync`. `docker-compose.yml` uses it. To build it yourself, add `-f docker-compose.build.yml`
- Documentation in English and Polish, screenshots, issue forms
- Each image is tried out before it's published: from an empty folder to the first film measured by a real Whisper
- `.env.example` and `docker-compose.yml` are in English. Without `TZ` in `.env` the time zone is now UTC, not Poland's. It can be changed in Settings
- First steps: if a folder isn't found, but one of the same name is mounted elsewhere, Napisync tells you what to enter
- With English pages, a corrected copy of a track inside the video is called `Movie.Corrected by Napisync.en.srt`. With Polish pages, and for copies already made, the name stays
- Diagnostics no longer shows Polish words on English pages. Keys hidden in the logs are shown as `[***]`

## Napisync 0.8.0

Struktura bazy bez zmian. Nowych zmiennych w `.env` nie ma. Po aktualizacji strony zostają po polsku, a języki napisów bez zmian.

- Interfejs po angielsku i po polsku: strony, powiadomienia, raport i komunikaty błędów. Wybór w Ustawieniach → „Wygląd i język” oraz na stronie logowania. Nowa instalacja zaczyna po angielsku
- Kreator po założeniu konta: Sonarr i Radarr z testem, dostęp do folderów, języki napisów, godziny pracy i strefa czasowa. Można go otworzyć ponownie pod adresem `/welcome`
- Język, w którym napisy nie są potrzebne, i strefa czasowa są teraz ustawieniami
- Stare kodowania także dla cyrylicy, greckiego, tureckiego, języków bałtyckich, rumuńskiego, hebrajskiego, arabskiego, perskiego, tajskiego, japońskiego, koreańskiego i chińskiego. Gdy nie ma pewności, plik zostaje bez zmian
- Nieprzetłumaczone linie są wskazywane także w napisach w innych językach niż polski
- Języki inne niż polski i angielski sprawdzono tylko na zmyślonych tekstach, nie na prawdziwych bibliotekach

## Napisync 0.7.3

No change of the database, no new variables in `.env`.

- Before an undo you see which version of the subtitles is there now and which one comes back: where it's from, when it was made and a few of its lines
- The buttons say “Go back to the previous version” and “Bring back the undone version”
- When a newer change has to be undone first, Napisync says so right after the click
- “About” in Settings: the authors, the program Napisync is based on, and the licence

## Napisync 0.7.2

No change of the database, no new variables in `.env`.

- Confirmations appear in a window of Napisync instead of the browser's. Deleting stands out, and on a phone the window slides up from the bottom
- Undoing a single change of subtitles doesn't ask, because it can be reversed in History
- A search in Bazarr that you click twice isn't queued twice
- “Other subtitles” says that the list is waiting while Bazarr is busy with something else
- After an undo you see again which release the subtitles come from, and the measurement of the undone version is gone
- “Measurement details” folds the skipped spots
- The “Anime” section shows only for animation, Japanese titles, and where it was set by hand

## Napisync 0.7.1

No change of the database, no new variables in `.env`.

- The translator's API key no longer gets into Activity or the logs. Bazarr puts it in the message about an error of Gemini. At the first start Napisync removes such keys from old entries
- When a late translation fails and Bazarr has deleted the file, the previous subtitles come back by themselves
- “Late subtitles from Bazarr” are queued only when Bazarr has finished. Those you clicked don't wait for the working hours
- The list of “Other subtitles” appears by itself once it has been fetched
- The reason for a failed replacement or translation is shown at the file, for example “Google's server is overloaded (503)”
- “Other subtitles” says which language it is about and lets you switch. Subtitles from Bazarr show their provider and release
- The top of the page counts jobs in the queue apart from those that wait for the working hours. A translation shows its progress and time
- “Test” of Jellyfin names the files Jellyfin doesn't know, when there are at most 3

## Napisync 0.7.0

No change of the database, no new variables in `.env`.

- A replacement by Bazarr waits until Bazarr has really finished. Until now Napisync checked the file at once and deleted its own copy, so subtitles that came later couldn't be undone. A late file goes to History, too, and can be undone
- Subtitles from Bazarr are compared with a second language that is in sync when the audio isn't enough
- “Other subtitles”: a list from Bazarr (provider, release, score) to choose from yourself. An uncertain result goes to review
- “Translate from English”: a machine translation by Bazarr, only when you click and only when the English subtitles are in sync
- A weekly report on Saturday at 19:00, to the addresses in Notifications (Discord, for example). Messages about single files are off by default, saved settings stay
- Notification addresses are masked in Settings, only their ends show
- The filter “Notes about the text” in the library: damaged characters, untranslated lines, long gaps
- Jellyfin and Plex: an error while refreshing shows in the logs, and “Test” of Jellyfin compares file paths, too
- The daily copy of the database is checked before it replaces the previous one. A failed copy shows in Activity

## Napisync 0.6.0

Changes the database (version 5). A copy is made before the change. No new variables in `.env`.

- Finds CC, hidden subtitles inside the picture. Napisync looks for them while checking a file, in 4 places of the video. The library has a filter “CC in the picture”, and “Select” → “Look for CC in the picture” checks the chosen titles
- “Cut CC” for one file or for selected titles, only when you click and never in a dry run. For now H.264 in MKV files
- Only the CC data in the picture change. Picture, sound, subtitles, length and seeking stay the same
- Before the swap Napisync checks the copy on the disk: checksum, tracks, duration, no CC, and the picture after seeking. Any error leaves the original in place
- The original stays in a hidden folder next to the video until you click “Looks good, delete the original”. “Bring back the original” works in a dry run, too

## Napisync 0.5.2

No change of the database or settings.

- A small drift (up to 0.6 s over the whole video) that no wrong frame rate explains goes to review, without a proposed fix

## Napisync 0.5.1

No change of the database or settings.

- A small difference between parts of a video (up to 0.6 s) no longer means “another cut”: such a result goes to review, without a proposed fix
- A fix proposed from the audio alone is compared with a second language that is in sync. When that one says the subtitles fit, the result goes to review
- “Measurement details” also show what the audio alone said when the comparison with another language decided

## Napisync 0.5.0

No change of the database or settings. The choice of spots is different, so another check may give another result than before.

- The spots are where somebody really speaks. Until now the program picked the moment just after a conversation (the error was in Subarr, too)
- A video with little dialogue: when evenly spread spots aren't enough, the program looks for conversations in the whole video. Spots from one part of it aren't enough for “in sync”
- Languages are compared both ways: English subtitles without a certain result are compared with Polish ones in sync, not only the other way round. Each language is still measured on its own first
- A wrong frame rate (25 instead of 23.976, for example) is recognised in Polish translations, too
- `python -m app.calibration` prints a table: what the program measured, what you said, and whether automatic fixing would have changed good subtitles. It only reads the database

## Napisync 0.4.4

No change of the database or settings.

- The state of the connection to Jellyfin in the bottom left corner
- “Test” at Jellyfin shows how many descriptions there are, and an example, so you see their language as well
- Once the connection to Jellyfin is saved, the descriptions are fetched by themselves

## Napisync 0.4.3

No change of the database or settings.

- “The subtitles fit” stays: “Check” doesn't overwrite your verdict as long as the video and the subtitles next to it don't change. “More” → “Withdraw your verdict” measures them again
- Subtitles you rated are the reference for another language of the same video whose own measurement gave no answer. Each language is still measured on its own

## Napisync 0.4.2

No change of the database or settings.

- Descriptions of movies and series in Jellyfin's language, if it's connected. Without it those from Sonarr and Radarr stay
- Subtitles embedded in a video are read once for all languages and remembered, so checks and clips of big videos take less time
- One odd spot no longer means “another cut”: such a result goes to review
- The connection to Jellyfin also works when its old way of logging in is switched off

## Napisync 0.4.1

Looks only. No change of the database or settings.

- Series and Movies use the whole width of the window, covers are bigger on big screens
- The title is only below the cover, not on it
- The number of titles is next to the heading
- A long label such as “9 not checked” fits in its frame
- “Pause” is called “Pause background work” and explains itself when you point at it

## Napisync 0.4.0

**Changes the database** (version 4). A copy is made by itself: `backups/przed-migracja-v3-*.db`. No new variables in `.env`.

**Reviewing by ear**
- 10-second clips with the original sound and two languages of subtitles side by side, with bars for speech and subtitles on a timeline
- Shifting everything, or the beginning and the end separately, visible on the clip at once. Saving goes the same way as a fix: copy, history, undo
- “Before and after” on the same clip for every fix, to approve or undo
- Clips are made when you click (or by themselves, if you switch that on). They have limits of size and age. The video isn't changed

**Languages and files**
- Any number of languages instead of two. From the third on they are first compared with subtitles already in sync, and the audio is listened to only when in doubt
- Each of several files in the same language has its own result, and a spare one can be put aside and brought back from History
- Notes about lines that look untranslated, long gaps and wrong characters. Only a note, the file isn't changed

**Interface**
- In Polish, with a light, dark and system theme, for phone and computer
- Series and Movies as covers or a list. An episode is one card with all languages and one “Check” button
- Live progress: the language and the spot, for example 3 of 5
- A “Logs” page with keys, passwords and notification addresses hidden
- Settings in sections, with a search. Animations can be switched off
- Notifications in Polish
- The note about writing to the library is up to date right after a write

**Housekeeping**
- The last 3 copies of the database from before migrations are kept, and notes about attempts in Bazarr go together with the files

## Napisync 0.3.1

Safety of subtitle texts. No change of the database or settings.

- A fix no longer loses text after an empty line inside a cue, and cues stuck together without an empty line move separately
- Before saving, and before adding to the “To apply” list, all of the text and the number of cues are compared. A difference means nothing is saved and the result is “Needs review”
- A cue moved to before the start of the video stays in the file
- A file in a language that isn't on the list (Bulgarian or Serbian, for example) is no longer taken for a file without a language
- With two files in the same language the choice is always the same
- Damaged characters in the name of a neighbouring file don't stop a check
- A limit of 20 MB for a subtitle file. Text made on purpose to hang the program doesn't
- Times that can't be read give “Needs review” with an explanation

## Napisync 0.3.0

**Changes the database** (version 3). A copy is made by itself: `backups/przed-migracja-v2-*.db`.

**Writing**
- The copy of the original goes to the data folder (`originals/`), outside the library, with a checksum. It stays until you delete it
- New subtitles are made next to the old ones under a hidden name and replace them in one move, so the video is never without subtitles
- A file that changed while it was measured isn't overwritten
- A write that was cut off (power, a stopped container, the NAS) is finished or rolled back with the next job
- The corrected version of embedded subtitles is a separate file, `<video>.Poprawione Napisync.pl.srt`. The video isn't changed
- Napisync no longer runs the one-time repairs after older versions of Subarr

**History and undo**
- The “History” page: changes before and after, undo one by one or a whole batch, undo an undo
- When a file has changed outside Napisync, bringing it back needs a confirmation, and the present version goes to the backup
- Changes of settings are in the history, too, and can be undone. Keys and passwords aren't stored there
- “Fix” in a dry run works out and checks the correction, but only adds it to the “To apply” list. Switching dry run off saves nothing by itself

**Other**
- An open page shows new results also while details are unfolded
- The setting “Keep original subtitles for (days)” is gone

## Napisync 0.2.0

**Changes the database.** Napisync first makes a copy, `backups/przed-migracja-*.db`, in the data folder. Files of monitored titles are measured once more, in the working hours.

**Two languages at once**
- A result of its own for Polish and English subtitles, without switching in Settings. Buttons work on one language
- When the audio isn't enough, Polish subtitles are compared with the English ones of the same file, if those are in sync. Subtitles of another film go to review
- Measurements that contradict each other give “Needs review”
- “Not applicable”: Polish productions, films with only Polish audio, and missing Polish subtitles where there is a voice-over or dubbing

**Measuring**
- Separate limits: subtitles up to 0.3 s late and up to 0.7 s early are in sync, the same for every way of measuring. The page shows the limit used
- After a fix the subtitles have to be within the limits, and the typical error has to drop at least by half
- A line cut off at the start of a clip no longer distorts the measurement

**Database**
- Migrations with versions: a copy, all or nothing, and no start with a database of a newer version
- `python -m app.timings "Title"` prints only the times of subtitles and speech, for tests on real files

## Napisync 0.1.0

The first version of the fork, based on Subarr 0.18.1. No change of the database.

**Safety of files**
- Dry run blocks every write in one module and every change in Bazarr, also for jobs that were already in the queue. The exception: bringing back an original that you click
- A search in Bazarr that is cut off brings back the previous subtitles
- Switched off for good: removing tracks and subtitles in other languages, making subtitles with Whisper, working with Dubbarr
- Off by default: automatic fixing, automatic replacement by Bazarr, cleaning of codes
- Bazarr's blacklist only when you click

**Measuring**
- Windows-1250 and ISO-8859-2 are recognised. An uncertain encoding goes to review and the file isn't changed
- Measured against the track in the original language, never against a voice-over. Without a reliable track: review
- Known pairs of frame rates with a tolerance of 0.0003 and the exact ratio for the correction
- Fixing without asking: at least 4 spots, and a known pair of frame rates or a constant shift of up to 30 s

**Library**
- Scans, webhooks and background checks only from 10:00 to 19:00. A job running at 19:00 stops and goes back to the queue
- Pages read only the database and don't wake the disks
- “Check all” works from the first visit to a title's page
- An empty answer or a sudden loss in Sonarr or Radarr removes nothing without a confirmation
- An unavailable NAS means a pause: results stay, jobs wait

**Access**
- Works behind a reverse proxy with `FORWARDED_ALLOW_IPS`. Traffic through a proxy always needs a login
- Webhooks have a token of their own in the `X-Webhook-Token` header. The API key in the address no longer works
- Keys don't get to the browser or the logs

**Installing**
- Its own `docker-compose.yml` and `.env.example`: a read-only library, UID/GID 1000, limits of CPU and memory

# Subarr (up to 0.18.1)

Subarr is created and maintained by [Jetring1992](https://github.com/Jetring1992). New versions are listed on the [Releases](https://github.com/Jetring1992/Subarr/releases) page, which starts at 0.16.3; earlier versions are below.

## 0.18.1 (2026-12-09)

- Remove other subtitles keeps your language's SDH and forced subtitles (setting, on by default); SDH files it had removed are put back from the backup folder; SDH tracks titled CC/HI/hearing are recognised

## 0.18.0 (2026-12-08)

- Generated subtitles: names the show's subtitles capitalise (and "I") are capitalised; learned per show; earlier generated subtitles fixed once

## 0.17.0 (2026-12-08)

- Settings → Backups: see how much room the backups take, and Clear video backups / Clear all backups

## 0.16.3 (2026-12-07)

- Releases: a GitHub release for every version, versioned images (`:0.16.3`, `:0.16.3-cuda`), and credits for Jetring1992 in the releases, images and README

## 0.16.2 (2026-12-06)

- Clean formatting codes out of every subtitle file Subarr checks (not just ones it wrote), once for the library and at each check; originals restorable

## 0.16.1 (2026-12-06)

- Clean ASS codes (`\h`, `\N`, `{\i1}`) out of SRT/VTT files Subarr writes; clean earlier ones once

## 0.16.0 (2026-12-05)

- Always write Show.en.srt (drop the extra-name option Bazarr can't read); rename existing files once; ask Bazarr to re-read shows after changes; Bazarr setup guide

## 0.15.2 (2026-12-04)

- Show/season buttons wrap instead of being cut off; episode rows stack on phones

## 0.15.1 (2026-12-04)

- Fix clean-up treating the subtitle Subarr wrote (re-timed/Bazarr/generated) as an extra; put back files it moved; count other subtitles, not episodes

## 0.15.0 (2026-12-04)

- Try Bazarr sets the title up in Bazarr (sync + a languages profile with your language) before searching; Remove other subtitles only counts files that have some

## 0.14.0 (2026-12-04)

- Tasks page: see what's running and queued, stop, cancel, run next, change a generation's model

## 0.13.0 (2026-12-04)

- Remove other subtitles button (episode, season, show); clean-up also removes duplicate files of your language once one checked out

## 0.12.2 (2026-12-03)

- Bazarr search crashing (HTTP 500): say why (no languages profile, show unknown to Bazarr, file not reachable) instead of the raw error, once

## 0.12.1 (2026-12-03)

- Bazarr: look up a file's Sonarr episode IDs when they weren't stored instead of giving up

## 0.12.0 (2026-12-03)

- Subtitle clean-up: keep only your language (one regular, one SDH, one forced), other languages out; Dubbarr follows Subarr's choice and can do the remux

## 0.11.0 (2026-12-03)

- Anime: check timing against the original audio, leave signs/songs/notes out, slack for dub-only, unclear dub falls back, Bazarr-only by default; per-show Auto/Always/Never

## 0.10.0 (2026-12-03)

- Bulk Fix all / Try Bazarr / Generate all in the library selection bar; failed Fix stops at Can't be fixed; fix episode page crash on results saved by older versions

## 0.9.2 (2026-12-03)

- Settings: Sonarr-style API key with Copy and Regenerate; real-port examples

## 0.9.1 (2026-12-03)

- Release the GPU when idle: Whisper runs in its own process

## 0.9.0 (2026-12-03)

- Connect to Dubbarr (optional): status both ways, shared audio info, take turns

## 0.8.0 (2026-12-03)

- Check All (monitored or not) and a library report

## 0.7.3 (2026-12-03)

- Select all / Clear in select mode (posters and table), readable Monitor button

## 0.7.2 (2026-12-03)

- Pick the Whisper model when generating too, not only when regenerating

## 0.7.1 (2026-12-02)

- Regenerate with another model (per episode and per season)

## 0.7.0 (2026-12-02)

- Better generated subtitles: name hints, keep old lines, model advice

## 0.6.2 (2026-12-02)

- Remove bad embedded tracks: also PGS, also after Bazarr; never a good one

## 0.6.1 (2026-12-02)

- Keep open sections and scroll position across refreshes; Expand/Collapse all

## 0.6.0 (2026-12-02)

- Fix all / Generate all / Check all per show and season; poster triangles

## 0.5.0 (2026-12-02)

- Ask Bazarr for a better subtitle before generating

## 0.4.0 (2026-12-02)

- Picture subtitles (PGS/VobSub): timing check, and trusted as good otherwise

## 0.3.0 (2026-11-30)

- Opt-in monitoring per show, and a schedule for automatic checks

## 0.2.0 (2026-11-30)

- Sonarr-style library to match Dubbarr: icon toolbar, filter menu, poster bars, select mode

## 0.1.0 (2026-11-30)

- Subarr: check subtitle sync, re-time or generate with Whisper

