# Napisync manual

**English** | [Polski](INSTRUKCJA.md)

[Back to the README](../README.md) | [Installation](INSTALL.md)

What every button and every setting does. The same text is in the program, under “Help” in the menu, with a search box.

> [!TIP]
> New here? Read [chapter 1](#ch-start) and [chapter 2](#ch-states). The rest is for looking things up.

The pictures show a made-up library.

<!-- Made by tools/build_manual.py from app/help.py. Change it there, not here. -->

<a id="contents"></a>

## Contents

1. [Where to begin, dry run and writing](#ch-start)
2. [What the states mean](#ch-states)
3. [The list of series and movies, choosing many](#ch-library)
4. [The page of a title: series, season, episode, “More”](#ch-title)
5. [Reviewing with clips, and shifting](#ch-review)
6. [Before and after, History, undoing, the “To apply” list](#ch-history)
7. [Tasks: order, pausing, stopping](#ch-tasks)
8. [Bazarr: other subtitles, human and machine translations](#ch-bazarr)
9. [CC in the picture](#ch-cc)
10. [Settings, section by section](#ch-settings)
11. [Account, messages and warnings](#ch-account)
12. [What can't be undone](#ch-final)

<a id="ch-start"></a>

## 1. Where to begin, dry run and writing

![The first steps: the addresses and keys of Sonarr and Radarr](img/first-steps.png)

<details>
<summary>In this chapter</summary>

- Buttons of the first steps: [Next](#b-next), [Back](#b-back), [Check again](#b-folders-again), [Choose a movie / Choose a series / Connect Sonarr or Radarr](#b-first-title)

</details>

Napisync checks whether subtitles appear at the same moment as the words are spoken. When they don't, it can correct their times. When it isn't sure, it asks you.

### The first file

1. In “First steps” connect Sonarr or Radarr, check the folders, and choose the languages and the working hours.
2. Open “Series” or “Movies” and choose one title you know well.
3. Press [“Check”](#b-check) next to an episode or a movie. This takes a few minutes. The top of the page shows what is being done.
4. Look at the result. The chapter [What the states mean](#ch-states) says what to do with each one.
5. When you trust the results, press [“Monitor”](#b-monitor) on the titles Napisync should look after.

<a id="ch-dryrun"></a>

### Dry run: only looking

A new installation has **dry run** switched on. Napisync then checks subtitles and says what it would do, but it doesn't change any file in your library, and it doesn't order anything from Bazarr. You see “Dry run” at the top of every page. When it is off, the same place says “Live”.

With dry run on, [“Fix”](#b-fix) still works out the correction and tests it. Instead of saving it, Napisync puts it on the “To apply” list in “History”. Undoing earlier changes is the one thing that is allowed to write in dry run.

<a id="ch-writing"></a>

### Letting it save fixes

There are two locks, and both have to be open:

- **In the .env file:** `NAPISYNC_MEDIA_MODE=rw`, then `docker compose up -d`. Without it the container can't write to the library at all.
- **In Settings:** switch off [“Dry run”](#s-dry_run) and press “Save”.

Switching dry run off doesn't change any file by itself. Fixes that wait on the “To apply” list wait on until you approve them.

<a id="ch-difference"></a>

### Monitor, Check, Fix: what is the difference

| What | When it works | Changes files? |
|---|---|---|
| “Monitor” | All the time, in the working hours | No |
| “Check” | Once, right after the click | No |
| “Fix” | Once, right after the click | Yes, one language of one file |
| “Fix the certain ones” | Once, right after the click | Yes, many files |
| “Fix timing without asking” | By itself, after each check of a monitored title | Yes |
| “Settle doubtful ones without asking” | By itself, once Napisync has listened to the whole film | Yes |
| “Look for better subtitles in Bazarr” | By itself, when a check says “Can't be fixed” | Yes |

- **“Monitor”** says which titles Napisync looks after. It checks their files, and later every new or changed file, in the working hours. Monitoring alone only gives results. Titles without it are left alone until you click something.
- **“Check”** measures one file now and shows the result. It doesn't correct the times. You can use it on any title, monitored or not.
- **“Fix”** corrects the times in one language of one file. It works out the correction from the measurement and tests it at other spots of the video. If the test fails, nothing is saved.
- **“Fix the certain ones”** does the same for a whole season or title, but only where the measurement leaves no doubt. The rest is counted as “To look at one by one”.
- **“Fix timing without asking”** is a switch in Settings, off at first. With it on, Napisync presses “Fix” for you in monitored titles, when the case is simple. This also happens after you press “Check” there.
- **“Settle doubtful ones without asking”** is the autopilot, a switch in Settings, off at first. When the quick check is in doubt, Napisync listens to the whole film anyway. With this switch on, it also saves the correction it found, without waiting for your click. [More about it](#s-autopilot).
- **“Look for better subtitles in Bazarr”** is a switch in Settings too, also off at first. It isn't about times. When subtitles belong to another film or episode, no shift will help, so Napisync asks Bazarr for others and keeps them only if they are in sync.

**Example.** A new episode arrives at 22:00, and its subtitles are 2 seconds late. The title is monitored, the working hours are 10-19.

- With the default settings: the next day after 10:00 the episode gets the state “Out of sync”. The file stays as it was until you press “Fix”.
- With “Fix timing without asking” on and dry run off: the next day after 10:00 the subtitles are corrected, and you find the change in “History”.
- When the title isn't monitored: nothing happens until you press “Check”.

One more switch can change files without a click: [“Remove junk codes from files”](#s-clean_codes). It is off at first, too.

### Buttons of the first steps

<a id="b-next"></a>

#### Next

Saves what you entered on this step and opens the next one. On the first step it tries the connections, and saves them only if they work.

- **When you see it:** On each step except the last one. You can open the first steps again at any time at the address `/welcome`.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Go back a step, or change it in Settings.

<a id="b-back"></a>

#### Back

Opens the step before this one. What you typed here without pressing “Next” is lost.

- **When you see it:** From the second step on.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

<a id="b-folders-again"></a>

#### Check again

Looks again whether Napisync can see the main folders of Sonarr and Radarr, with the paths you typed below. It doesn't save the paths: “Next” does.

- **When you see it:** On the “Folders” step.
- **Changes files:** No.
- **Wakes the disks:** Yes. It opens the main folders.
- **How to undo it:** There is nothing to undo.

<a id="b-first-title"></a>

#### Choose a movie / Choose a series / Connect Sonarr or Radarr

Opens the list of movies or series, so that you can choose the first title. Without a connection it leads back to the first step.

- **When you see it:** On the last step.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

[↑ Back to the contents](#contents)

<a id="ch-states"></a>

## 2. What the states mean

Each language of a file has a state of its own, so the Polish subtitles can be in sync while the English ones are off.

<a id="ch-measuring"></a>

### How Napisync measures

It listens to a few spots of the video, 5 to start with. When people speak the language of the subtitles, it writes down the words and compares when each was said with when the line appears. When the languages differ, it compares when somebody talks with when a line is on the screen. Subtitles in two languages are also compared with each other.

A few spots are a sample. When they leave a doubt, Napisync listens to the whole film once and compares every line. This happens in monitored titles, in the working hours, after the other checks. What was heard is kept, so other subtitles for the same film can be compared without reading it again. This is a [setting](#s-listen_whole), and it is on at first.

“In sync” means: at most 0.3 seconds late and at most 0.7 seconds early. You can change both numbers in [Settings](#s-accept_late).

### Good

- **“In sync”**: the lines appear when the words are spoken. There is nothing to do. You see the same state after you say yourself that the subtitles match, or accept them [with the slider](#ch-slider).
- **“Fixed”**: Napisync corrected the times, or you shifted them. Watch a moment with [“Before and after”](#b-before-after). After the next check the state changes to “In sync”.
- **“Replaced by Bazarr”**: other subtitles came through Bazarr, and they fit.
- **“From a disc, counted as good”**: picture subtitles from a Blu-ray or DVD. They were made for this very video, so Napisync trusts them, although it couldn't confirm their times. There is a [setting](#s-trust_disc_subs) for this.

### To do

- **“Out of sync”**: the text seems right, the times are not. Press [“Fix”](#b-fix). If there is a note that the correction didn't check out, or if you have doubts, first choose “Listen and shift” in “More”.
- **“Can't be fixed”**: a change of times won't help. The subtitles belong to another film or episode, they are pictures with wrong times, or Bazarr had nothing better. Now and then it's the video that is another film: when its length is far from what Radarr says, the page of the title tells you. Choose others: [“Look in Bazarr”](#b-bazarr) or [“Other subtitles”](#b-other). If you think it's a mistake, listen first.
- **“No subtitles”**: there are no subtitles in this language next to the video or inside it. Press “Look in Bazarr”. If the file is there, check its name: it has to begin like the name of the video, for example `Movie.mkv` and `Movie.en.srt`.
- **“Needs review”**: Napisync isn't sure. The sentence next to the state says why, for example that too little is said in the film. Press [“Review”](#b-review), watch a few clips and decide.
- **“Picture subtitles only”**: the subtitles are pictures, so there is no text to compare and nothing Napisync could correct. Watch them in your player. If they are off, look for others in Bazarr.
- **“Error”**: the check wasn't possible, for example because the file can't be read or isn't there. The sentence next to it says why. Put that right and press “Check”.

### In progress

- **“Bazarr is looking”**: the order to Bazarr waits in the queue or is being carried out.
- **“Waiting for Bazarr”**: the downloads for today are used up, or Bazarr doesn't answer. Napisync tries again by itself.
- **“Not checked”**: nobody has measured this file yet, or it has changed. A monitored title gets checked by itself, for others press “Check”.

### Left alone

- **“Ignored”**: you said so, or you undid a change. Napisync doesn't touch these subtitles until you press “Check” or “Check again from now on”.
- **“Not applicable”**: subtitles aren't needed, because the film is in your own language. Which one that is you choose under [“Audio that needs no subtitles”](#s-home_language). You also see it when hardly anything is said in the film, so there is nothing to measure by.

### Colours and the menu

Green is good, orange needs something done, blue needs a look, red is an error, grey says nothing. In the menu “Out of sync” also counts “Can't be fixed”, and “Needs review” also counts “Picture subtitles only” and “Error”. “Being replaced” is about files for which Bazarr is looking for something.

[↑ Back to the contents](#contents)

<a id="ch-library"></a>

## 3. The list of series and movies, choosing many

![The list of movies: covers, with the state of the subtitles in each language under them](img/library.png)

<details>
<summary>In this chapter</summary>

- Above the list: [Sync](#b-sync), [Check everything](#b-check-library), [Select / Done selecting](#b-select), [The filters, for example “Out of sync 3”](#b-filter)
- The bar for selected titles: [Select all / Clear](#b-select-all), [Monitor / Monitored / Don't monitor](#b-monitor), [Check again](#b-check-selected), [Fix / All languages / Only](#b-fix-selected), [Look in Bazarr](#b-bazarr-selected)

</details>

“Series” come from Sonarr and “Movies” from Radarr. Each cover has a line for every language: what is wrong, or for example “8 of 8” when all is well. A bookmark in the corner means that the title is monitored. “Fixed, have a look” means that Napisync changed something you haven't approved yet.

Above the list you can search, sort, and show only monitored titles or only one state. Three of the filters aren't states: “CC in the picture” ([chapter](#ch-cc)), “Good ones swapped” ([“Guard”](#b-guard)) and “Notes about the text”. A note is a hint, for example that some lines aren't translated or that the letters are broken. Nothing is changed because of it.

### Many titles at once

Press “Select”, click the covers, and a bar with buttons appears. In the “List” view there are boxes next to the titles all the time. With the buttons that check or look, a choice of up to 10 titles runs right away, and a bigger one waits for the working hours.

### Above the list

<a id="b-sync"></a>

#### Sync

Gets the current list of titles from Sonarr and Radarr at once. A scan of the files of monitored titles joins the queue. It looks for new and changed files and has them checked.

- **When you see it:** Always, above the list.
- **Changes files:** No.
- **Wakes the disks:** The list of titles: no. The scan: yes, so it waits for the working hours.
- **How to undo it:** There is nothing to undo.

<a id="b-check-library"></a>

#### Check everything

Has every file of every title on the list checked once, also of titles that aren't monitored. If you have searched or filtered, only the titles shown. Files that haven't changed since they were measured are left out, and so are those you ignore. The first time a big library takes days: each file needs a few minutes.

- **When you see it:** Always, above the list. It is greyed out when the list is empty.
- **Changes files:** Checking alone: no. In monitored titles the switches from Settings still apply, for example “Fix timing without asking”.
- **Wakes the disks:** Yes, but it works only in the working hours.
- **How to undo it:** Remove the group from the queue on “Tasks”. Results that are there already stay.

<a id="b-select"></a>

#### Select / Done selecting

Switches choosing on and off. While it's on, a click on a cover selects the title instead of opening it. On the page of a series a box shows next to every season and episode; the one of a season selects all its episodes.

- **When you see it:** Always, above the list, and on the page of a series above the seasons. While you're choosing, the button says “Done selecting”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

<a id="b-filter"></a>

#### The filters, for example “Out of sync 3”

Shows only the titles with this state. The number says how many there are. A title counts when at least one of its files has the state.

- **When you see it:** Under the search field. On a phone it's a list to choose from.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Choose “All”.

### The bar for selected titles

<a id="b-select-all"></a>

#### Select all / Clear

Selects all the titles shown, or none.

- **When you see it:** In the bar that appears while you're choosing.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

<a id="b-monitor"></a>

#### Monitor / Monitored / Don't monitor

“Monitor” hands the title over to Napisync: it checks all its files in the working hours, and later every new or changed one. “Monitored” shows that this is on, and a click on it switches it off. “Don't monitor” does the same for all selected titles. The results stay.

- **When you see it:** On the page of a title, in the bar for selected titles, and as a bookmark in the “List” view.
- **Changes files:** Not by itself. But only in monitored titles do “Fix timing without asking”, “Settle doubtful ones without asking”, “Look for better subtitles in Bazarr” and “Remove junk codes from files” work, if you have switched them on.
- **Wakes the disks:** “Monitor” does: it looks right away which files are there. The measuring itself waits for the working hours.
- **How to undo it:** Click it again.

<a id="b-check-selected"></a>

#### Check again

Checks the files of the selected titles that are new or have changed since they were measured. Files you ignored are checked again, too.

- **When you see it:** In the bar for selected titles.
- **Changes files:** Just like [“Check”](#b-check).
- **Wakes the disks:** Yes. Up to 10 titles right away, more in the working hours.
- **How to undo it:** Remove the jobs on “Tasks”.

<a id="b-fix-selected"></a>

#### Fix / All languages / Only

Works like [“Fix the certain ones”](#b-fix-sure) for all selected titles: only files where the measurement leaves no doubt. With several languages you choose all of them or one. Afterwards a message says how many are left to look at one by one.

- **When you see it:** In the bar for selected titles.
- **Changes files:** Yes, the subtitle file. The original goes to the backup first. While dry run is on, nothing is saved: the fix goes to the [“To apply”](#ch-history) list.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** “Undo the whole batch” in History.

<a id="b-bazarr-selected"></a>

#### Look in Bazarr

Looks for other subtitles in the selected titles, only for the languages that have none, can't be fixed or are pictures. How the search goes: [“Look in Bazarr”](#b-bazarr).

- **When you see it:** In the bar for selected titles, when Bazarr is connected.
- **Changes files:** Yes, when something fits. The original goes to the backup. The button works only when dry run is off.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** [“Undo”](#b-undo) in History, or “Go back to the previous version” in “More”. The original is in the backup. An entry on Bazarr's blacklist stays.

[↑ Back to the contents](#contents)

<a id="ch-title"></a>

## 4. The page of a title: series, season, episode, “More”

![The page of a movie: one language corrected, the other in sync, the measured spots below](img/item.png)

<details>
<summary>In this chapter</summary>

- Whole title and season: [Check everything / Check the movie / Check the whole season](#b-check-title), [Check from scratch](#b-check-scratch), [Check the selected](#b-check-episodes), [Fix the selected](#b-fix-episodes), [Fix the certain ones / All languages / Only](#b-fix-sure), [Look in Bazarr](#b-bazarr-many), [Look for human translations](#b-human-many), [Expand all / Collapse all](#b-expand)
- One episode or movie: [Check](#b-check), [Fix](#b-fix), [Review](#b-review), [Before and after](#b-before-after), [Use the other file, it's in sync](#b-other-file), [More](#b-more)
- The “More” menu of one language: [Listen and shift](#b-listen), [Accept those on the list](#b-accept), [Take them back](#b-accept-back), [Withdraw your verdict](#b-forget), [Guard](#b-guard), [Don't guard](#b-guard-off), [Bring back the good ones](#b-guard-restore), [Keep the new ones](#b-guard-new), [Go back to the previous version / Bring back the undone version](#b-back-version), [Look in Bazarr / Find other subtitles](#b-bazarr), [Ask again now](#b-ask-again), [Keep asking / Start asking](#b-keep-asking), [Stop asking](#b-stop-asking), [Don't look any more](#b-search-off), [Other subtitles / Choose from a list](#b-other), [Look for a human translation](#b-human), [Remove from the list (human translations)](#b-human-off), [Translate from English / Translate](#b-translate), [Put this file aside](#b-aside), [Ignore / Leave it as it is](#b-ignore), [Check again from now on](#b-unignore)
- At the bottom of the page: [Anime: Automatic / Always anime / Never](#b-anime)

</details>

At the top are the buttons for the whole title. Each season has the same buttons for its own episodes. Below, every file has one “Check” button and a row for each language: the state, a sentence that explains it, and what you can do.

What you click here runs right away, also outside the working hours and while the background work is paused. One job runs at a time, so when something is already running, yours waits for it to finish.

Two or more subtitle files in one language are listed separately, because your player may pick any of them. “Another file” is the one Napisync doesn't use.

“Measurement details” shows every spot that was measured. “Difference” with a plus means that the subtitles are late there, with a minus that they are early.

### Whole title and season

<a id="b-check-title"></a>

#### Check everything / Check the movie / Check the whole season

Checks the files of the title or the season one after another, but only those that need it: new ones, those whose video or subtitles have changed since the last measurement, and all of them after you change a setting of the measuring. The page then says how many were left out.

Measuring a whole season takes hours, going through one that hasn't changed takes seconds. Files you ignored are checked again, too. “Check the movie” always measures.

- **When you see it:** At the top of the page (“Check everything” or “Check the movie”) and in every season (“Check the whole season”).
- **Changes files:** Just like [“Check”](#b-check).
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** Remove the jobs on “Tasks”. Results that are there already stay.

<a id="b-check-scratch"></a>

#### Check from scratch

Measures all files of the title or the season again, also those that haven't changed. You rarely need it: when you don't trust the results, for example. Subtitles you rated yourself keep your verdict.

- **When you see it:** On the page of a series, next to “Check everything” and “Check the whole season”.
- **Changes files:** Just like [“Check”](#b-check).
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** Remove the jobs on “Tasks”.

<a id="b-check-episodes"></a>

#### Check the selected

Checks the selected episodes that are new or have changed since they were measured. The others are left out. Episodes you ignored are checked again, too. To measure an episode in any case, press “Check” next to it.

- **When you see it:** In the bar for selected episodes.
- **Changes files:** Just like [“Check”](#b-check).
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** Remove the jobs on “Tasks”.

<a id="b-fix-episodes"></a>

#### Fix the selected

Finds out which of the selected episodes need a correction, and corrects those:

- subtitles that are certainly out of sync are corrected,
- episodes that haven't been measured yet are measured first, and corrected if the result leaves no doubt,
- subtitles in sync stay as they are,
- the doubtful ones stay as they are, and a message says how many of those already measured there are.

With several languages you choose all of them or one.

- **When you see it:** In the bar for selected episodes.
- **Changes files:** Yes, the files of subtitles that are certainly out of sync. In dry run the fixes only go to the “To apply” list.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** “Undo” in “History”, also for all of them at once.

<a id="b-fix-sure"></a>

#### Fix the certain ones / All languages / Only

Corrects the times in all the files where the measurement leaves no doubt. The number says how many files that is. When more than one language has such files, a list opens: all languages, or only one. The languages you don't choose stay as they are.

A case is certain when words were heard (or the subtitles were compared with ones in another language whose words were heard), at least 4 spots agree, and the error is simple: the same shift of at most 30 seconds everywhere, or a known mistake in the frame rate. Subtitles made for another cut of the film, where the shift jumps, count only when Napisync has [listened to the whole film](#s-listen_whole) and its correction passed the test there.

The correction is tested at other spots, just as with “Fix”.

- **When you see it:** When there is at least one such file. The others are counted next to it as “To look at one by one”: open them, listen, and use “Fix” there.
- **Changes files:** Yes, the subtitle file. The original goes to the backup first. While dry run is on, nothing is saved: the fix goes to the [“To apply”](#ch-history) list.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** “Undo the whole batch” in History, or one file at a time.

<a id="b-bazarr-many"></a>

#### Look in Bazarr

Asks Bazarr for other subtitles for all files that have a language without subtitles, one that can't be fixed, or only picture subtitles. How the search goes: [“Look in Bazarr”](#b-bazarr).

Languages of these files that are “Out of sync” or “Needs review” are left as they are.

- **When you see it:** When there are such files and Bazarr is connected.
- **Changes files:** Yes, when something fits. The original goes to the backup. The button works only when dry run is off.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** [“Undo”](#b-undo) in History, or “Go back to the previous version” in “More”. The original is in the backup. An entry on Bazarr's blacklist stays.

<a id="b-human-many"></a>

#### Look for human translations

Puts all the machine translations of this season or title on a list and looks in Bazarr for subtitles written by people. As many as today's downloads allow go first, the rest on the next days. See [“Look for a human translation”](#b-human).

- **When you see it:** When there are machine translations and Bazarr is connected.
- **Changes files:** Yes, where a human translation fits. Elsewhere the present subtitles stay. The button works only when dry run is off.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** [“Delete all”](#b-human-clear) on “Tasks” stops the search. [“Undo”](#b-undo) in History, or “Go back to the previous version” in “More”. The original is in the backup.

<a id="b-expand"></a>

#### Expand all / Collapse all

Opens or closes all seasons on the page. In this manual it opens all descriptions.

- **When you see it:** When there is more than one season.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

### One episode or movie

<a id="b-check"></a>

#### Check

Measures this file now and shows the result. It always looks at all languages, because it compares them with each other. It also looks for [CC in the picture](#ch-cc).

A few minutes is normal. Subtitles you have rated yourself keep your verdict, as long as the files don't change. Ignored subtitles are checked again.

- **When you see it:** Next to every episode and movie file.
- **Changes files:** Not by itself. In a monitored title with dry run off, the switches you have turned on in Settings apply after the check: “Fix timing without asking”, “Settle doubtful ones without asking”, “Look for better subtitles in Bazarr”, “Remove junk codes from files”. In a title that isn't monitored it only reports.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** There is nothing to undo.

<a id="b-fix"></a>

#### Fix

Corrects the times in this one language. The words stay as they are.

1. Napisync takes the last measurement. If the file or a setting has changed since then, or a correction was refused before, it measures again.
2. It works out the correction: a shift, a stretch (when the frame rate was wrong), or different shifts for different parts of the film. A wrong speed and different parts at once can be corrected when there are subtitles in another language that are in sync, or after Napisync has [listened to the whole film](#s-listen_whole).
3. It listens at other spots to see whether the corrected subtitles fit and are clearly better than before. After listening to the whole film this isn't needed: the correction was already tried on lines all over it.
4. Only then does it save them.

If step 3 fails, nothing is changed. The state stays “Out of sync”, and a sentence says why.

A file next to the video keeps its name. For subtitles inside the video a new file appears next to it, for example `Movie.Corrected by Napisync.en.srt`, and the video stays as it was.

- **When you see it:** Next to a language with the state “Out of sync”.
- **Changes files:** Yes, the subtitle file. The original goes to the backup first. While dry run is on, nothing is saved: the fix goes to the [“To apply”](#ch-history) list.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** [“Undo”](#b-undo) in History, or “Go back to the previous version” in “More”. The original is in the backup.

<a id="b-review"></a>

#### Review

Opens the page where you watch short clips with the subtitles and decide yourself. If there are no clips yet, the click has them made. [More about it](#ch-review).

- **When you see it:** Next to “Needs review”. On the “Out of sync” page of the menu also next to “Out of sync” and “Can't be fixed”.
- **Changes files:** No.
- **Wakes the disks:** Yes, when the clips have to be made.
- **How to undo it:** There is nothing to undo.

<a id="b-before-after"></a>

#### Before and after

Shows the video with the subtitles as they were and as they are now, so that you can compare. If there are no clips yet, the click has them made.

- **When you see it:** After a fix, a shift, or new subtitles from Bazarr. The button is green until you approve the change.
- **Changes files:** No.
- **Wakes the disks:** Yes, when the clips have to be made.
- **How to undo it:** There is nothing to undo.

<a id="b-other-file"></a>

#### Use the other file, it's in sync

Takes the present subtitle file away from the video and uses the other one in this language, which is in sync. Then the file is checked again.

- **When you see it:** When there are two files in one language, the one in use isn't good, and the other is in sync.
- **Changes files:** Yes. The file moves from the library to the backup. The button works only when dry run is off.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** [“Undo”](#b-undo) in History, or “Go back to the previous version” in “More”. The original is in the backup.

<a id="b-more"></a>

#### More

Opens a menu with the less common actions. They are described in the next part.

- **When you see it:** Next to every language.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

### The “More” menu of one language

<a id="b-listen"></a>

#### Listen and shift

Opens the same page as “Review”. You can check subtitles by ear and shift them by hand, whatever their state is.

- **When you see it:** For all subtitles that have text, except when “Review” is there already.
- **Changes files:** No.
- **Wakes the disks:** Yes, when the clips have to be made.
- **How to undo it:** There is nothing to undo.

<a id="b-accept"></a>

#### Accept those on the list

Choose with the slider how far off subtitles may be. The list shows only those that fit, and this button marks all of them as in sync. The files don't change.

- **When you see it:** On the lists “Needs review” and “Out of sync”, when there is something to choose from.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** “Take them back”.

<a id="b-accept-back"></a>

#### Take them back

Everything you accepted with the slider goes back to where it was.

- **When you see it:** On the same lists, when something was accepted that way.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Accept them again.

<a id="b-forget"></a>

#### Withdraw your verdict

Forgets that you said these subtitles match, and measures the file again.

- **When you see it:** When you have rated these subtitles as matching.
- **Changes files:** No.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** Rate them again.

<a id="b-guard"></a>

#### Guard

Says that these subtitles are good. Napisync keeps a copy of them in its own folder and notices when another program changes or deletes the file. Then the page and a notification (“A file to review”) say so, and one click brings the good ones back. Nothing is brought back by itself.

Why it matters: Bazarr looks for better subtitles for some days after a download and can shift subtitles by itself. It doesn't ask whether somebody has corrected the file meanwhile.

- Saying in the review that subtitles match guards them, too.
- When Napisync corrects or shifts guarded subtitles, the corrected ones are guarded from then on.
- When you have them replaced or translated, or another video takes the place of this one, guarding ends.
- Titles that aren't monitored are watched, too. Napisync looks with every scan, in the working hours, and only at sizes and times as long as nothing has changed.

In the bar for selected episodes the button guards those that are in sync and in a file next to the video.

- **When you see it:** In “More”, when the subtitles are good and in a file next to the video, and in the bar for selected episodes.
- **Changes files:** No, it only makes a copy for itself.
- **Wakes the disks:** Yes, it reads the subtitle file.
- **How to undo it:** “Don't guard”.

<a id="b-guard-off"></a>

#### Don't guard

Napisync stops watching over these subtitles. The file stays as it is.

- **When you see it:** In “More”, while the subtitles are guarded.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** “Guard”.

<a id="b-guard-restore"></a>

#### Bring back the good ones

Puts the guarded version back, byte for byte, with the result it had. If the other program swaps them again and again, switch off upgrading in Bazarr, or shorten it: Settings > Subtitles.

- **When you see it:** When another program has changed guarded subtitles.
- **Changes files:** Yes. What is there now goes to the backup. The button works only when dry run is off.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** [“Undo”](#b-undo) in History, or “Go back to the previous version” in “More”. The original is in the backup.

<a id="b-guard-new"></a>

#### Keep the new ones

The version from the other program is the good one now: Napisync guards that one and forgets the old copy.

- **When you see it:** When another program has changed guarded subtitles.
- **Changes files:** No.
- **Wakes the disks:** Yes, it reads the subtitle file.
- **How to undo it:** The old version may still be in the backups in “History”.

<a id="b-back-version"></a>

#### Go back to the previous version / Bring back the undone version

Undoes the last change of these subtitles. A window first shows what is there now and what would come back. After you have undone something, the same place says “Bring back the undone version”, which takes the undoing back.

“… despite the changes” appears when somebody changed the file outside Napisync after the fix. Their version goes to the backup.

- **When you see it:** When Napisync has changed these subtitles and the backup is still there.
- **Changes files:** Yes, also in dry run. Afterwards the state is “Ignored”, so that nobody corrects the file again. Press “Check” to have it looked after once more.
- **Wakes the disks:** Yes. It writes to the library.
- **How to undo it:** “Bring back the undone version”.

<a id="b-bazarr"></a>

#### Look in Bazarr / Find other subtitles

Looks for other subtitles in this language and tries them, one after another, until some fit.

1. If Bazarr downloaded the present ones, they go on its blacklist. Bazarr deletes them, never picks them again, and looks for others.
2. Napisync measures what came. If only the times are off, it corrects them.
3. The first ones that fit stay. If none do, the previous ones come back.

It tries at most [3 per file](#s-bazarr_candidates) and keeps to the [daily limit](#s-bazarr_daily_limit). When nothing fits, the state is “Can't be fixed”, even if it was “Out of sync” before. Press “Check” to get the measurement and the “Fix” button back.

When the daily limit is used up or a provider is resting, the search waits, usually until the next day. Meanwhile the state stays as it was, and you can still press “Fix”. For several episodes at once: “Select” on the page of a series, then “Look in Bazarr”. Then only languages without subtitles or with ones that can't be fixed are looked for.

- **When you see it:** In “More”, when the state isn't good. On the review page as “Find other subtitles”, after “These subtitles are not for this movie”.
- **Changes files:** Yes, when something fits. The original goes to the backup. The button works only when dry run is off.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** [“Undo”](#b-undo) in History, or “Go back to the previous version” in “More”. The original is in the backup. The entry on the blacklist stays. You can remove it in Bazarr.

<a id="b-ask-again"></a>

#### Ask again now

Shown when Bazarr couldn't ask one of its subtitle providers, because the provider is resting. Without a click Napisync tries again the next day.

The click asks Bazarr whether the provider still rests. If it's back, the search starts at once. If not, a message says who is resting and what Bazarr says about when it will be back, and the file waits on. Asking doesn't use up any downloads and doesn't touch the disks.

- **When you see it:** Next to a language that waits for a provider, and in the bar for selected episodes when there are such files.
- **Changes files:** Yes, when the provider is back and something fits. The button works only when dry run is off.
- **Wakes the disks:** Only when a search starts.
- **How to undo it:** [“Undo”](#b-undo) in History, or “Go back to the previous version” in “More”. The original is in the backup.

<a id="b-keep-asking"></a>

#### Keep asking / Start asking

The same as [“Ask again now”](#b-ask-again), but several times: you choose how many times (1 to 15) and how often (every 5 minutes to every 2 hours). It goes on outside the working hours and after midnight, because you wanted it, and it survives a restart. When a provider is back, the search starts. After the last time the file waits for the next day.

However many files wait, Bazarr gets one short question for all of them.

- **When you see it:** Next to a language that waits for a provider, and in the bar for selected episodes when there are such files.
- **Changes files:** Yes, when a provider is back and something fits. The button works only when dry run is off.
- **Wakes the disks:** Only when a search starts, which may be at night.
- **How to undo it:** “Stop asking”.

<a id="b-stop-asking"></a>

#### Stop asking

Ends “Keep asking”. The files wait for the next day again.

- **When you see it:** Next to a language that is asked about again, and in the menu “Keep asking” in the bar for selected episodes.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** “Keep asking”.

<a id="b-search-off"></a>

#### Don't look any more

Takes back a search in Bazarr that waits. The present subtitles stay.

- **When you see it:** Next to a language that waits for Bazarr. A fix that succeeds takes the search back by itself.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** “Look in Bazarr”.

<a id="b-other"></a>

#### Other subtitles / Choose from a list

Opens a page with a list of what Bazarr can find. You choose the subtitles yourself. For languages other than English there is also a translation from English. [More about it](#ch-bazarr).

- **When you see it:** In “More”, when Bazarr is connected. On the review page as “Choose from a list”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

<a id="b-human"></a>

#### Look for a human translation

Looks in Bazarr for subtitles written by a person, to replace this machine translation. Each one is measured, and corrected if needed. Other machine translations are left out. If nothing fits, the present subtitles stay. Nothing goes on the blacklist.

- **When you see it:** In “More”, when the subtitles are a machine translation and Bazarr is connected.
- **Changes files:** Yes, when something fits. The button works only when dry run is off.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** [“Undo”](#b-undo) in History, or “Go back to the previous version” in “More”. The original is in the backup.

<a id="b-human-off"></a>

#### Remove from the list (human translations)

Napisync stops looking for a human translation of these subtitles. The present ones stay.

- **When you see it:** In “More”, while these subtitles wait on the list.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** “Look for a human translation”.

<a id="b-translate"></a>

#### Translate from English / Translate

Has Bazarr translate the English subtitles of this video. The new ones take over the times of the English ones, so those have to be in sync first. It's a machine translation and may have mistakes. Which translator does the work you choose in Bazarr: Google Translate needs no key, Gemini needs an API key, Lingarr is a program of its own. The window names the translator before you agree. If the key or the address is missing in Bazarr, it says where to put it. Whether a key works shows only during the translation. It can take up to an hour.

- **When you see it:** In “More” for languages other than English, and on the page “Other subtitles”. Bazarr has to be connected.
- **Changes files:** Yes. The previous subtitles go to the backup. The button works only when dry run is off.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** [“Undo”](#b-undo) in History, or “Go back to the previous version” in “More”. The original is in the backup.

<a id="b-aside"></a>

#### Put this file aside

Moves one of several subtitle files in the same language out of the library, so that the player can't pick it. The last file in a language can't be put aside. Then the file is checked again.

- **When you see it:** When there is more than one file in a language: in “More”, and next to “Another file”.
- **Changes files:** Yes. The file moves to the backup. The button works only when dry run is off.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** [“Undo”](#b-undo) in History puts it back.

<a id="b-ignore"></a>

#### Ignore / Leave it as it is

Tells Napisync to leave these subtitles alone. Checks skip them, also in monitored titles, and a fix that waits on “To apply” is dropped.

- **When you see it:** In “More”. On the review page as “Leave it as it is”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** “Check again from now on” in “More”.

<a id="b-unignore"></a>

#### Check again from now on

Ends the ignoring and checks the file right away.

- **When you see it:** In “More”, when the state is “Ignored”.
- **Changes files:** Just like [“Check”](#b-check).
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** “Ignore”.

### At the bottom of the page

<a id="b-anime"></a>

#### Anime: Automatic / Always anime / Never

Says whether this title is treated as anime: “Automatic”, “Always anime” or “Never”. Anime subtitles are usually translated from the Japanese, so for them Napisync compares the times with the original audio, without songs and on-screen text. The change works from the next check.

- **When you see it:** For animated and Japanese titles, and those recognised as anime.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Click it again.

[↑ Back to the contents](#contents)

<a id="ch-review"></a>

## 5. Reviewing with clips, and shifting

![A review: a clip with subtitles in two languages, bars showing speech and lines, and the buttons to decide](img/review.png)

<details>
<summary>In this chapter</summary>

- Clips and player: [Make the clips / Refresh the clips](#b-clips-make), [Play / Stop](#b-play), [The clips, for example “1. 5:20”](#b-clip)
- Shifting: [Whole movie / Start / End](#b-part), [−0.5 s, −0.1 s, +0.1 s, +0.5 s](#b-nudge), [Reset](#b-reset)
- Your decision: [The subtitles match / Save this shift](#b-rate-ok), [These subtitles are not for this movie](#b-rate-wrong), [I'll decide later](#b-later)

</details>

When Napisync isn't sure, you decide. The review page has up to five 10-second clips from the whole film, and draws the subtitles over the picture.

1. Press “Play” and watch the person who speaks. The line should appear when they begin.
2. Go through a few clips: one from the start, one from the middle, one from the end. An error often grows towards the end.
3. If the lines come late, move them with the minus buttons. If they come too early, use the plus buttons. You see the change at once.
4. When it fits, press the big green button.

Under the picture there are bars: “Speech” shows when somebody talks, the others show when the lines are on the screen. When the bars lie under each other, the subtitles fit. Click a bar to jump to that place.

When two languages wait for you, a link says which one to rate first: the one in the film's own language, else English. Napisync then compares the other one with it, and often you needn't rate that one any more.

The clips are only copies in Napisync's own data. The video isn't changed, and nothing on this page is saved until you press the green button.

<a id="ch-slider"></a>

### Many small differences at once

Not every small difference is worth a look. The pages “Needs review” and “Out of sync” in the menu have a slider, “Small differences”. Choose how far off subtitles may be for you, from 0.3 to 1.5 seconds. The list shortens to those that fit, and [“Accept those on the list”](#b-accept) marks them all as in sync. The files don't change, and [“Take them back”](#b-accept-back) returns them to the list.

### Clips and player

<a id="b-clips-make"></a>

#### Make the clips / Refresh the clips

Cuts short pieces out of the video and gets the subtitle lines around them. “Refresh the clips” does it again after the subtitles have changed.

- **When you see it:** On the page of a review or a change, when there are no clips or they are out of date.
- **Changes files:** No.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** [“Delete the clips”](#b-clips-clear) in Settings.

<a id="b-play"></a>

#### Play / Stop

Starts or stops the clip. A click on the picture does the same.

- **When you see it:** On the picture.
- **Changes files:** No.
- **Wakes the disks:** No. The clip comes from Napisync's data.
- **How to undo it:** There is nothing to undo.

<a id="b-clip"></a>

#### The clips, for example “1. 5:20”

Opens this clip. The time says where in the film it is.

- **When you see it:** Under “10-second clips”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

### Shifting

<a id="b-part"></a>

#### Whole movie / Start / End

Chooses what the shift buttons move. “Whole movie”: all lines by the same amount. “Start” or “End”: only that end, and the lines in between move gradually. Use this when the subtitles fit at the start and get worse and worse.

- **When you see it:** On the review page, when there is more than one clip.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

<a id="b-nudge"></a>

#### −0.5 s, −0.1 s, +0.1 s, +0.5 s

Moves the lines on this page by half a second or a tenth of a second: minus is earlier, plus is later. At most 30 seconds. Nothing is saved yet.

- **When you see it:** On the review page.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** “Reset”.

<a id="b-reset"></a>

#### Reset

Takes back your shift on this page.

- **When you see it:** After you have moved the lines.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

### Your decision

<a id="b-rate-ok"></a>

#### The subtitles match / Save this shift

Without a shift the button says “The subtitles match”. The state becomes “In sync”, and later checks don't change your verdict until the files change. The other languages may then be compared with these.

After you have moved the lines it says “Save this shift” and saves the corrected subtitles. Napisync doesn't measure them again: here your eyes decide.

- **When you see it:** On the review page, when the clips are ready.
- **Changes files:** “The subtitles match”: no. “Save this shift”: yes, and the original goes to the backup. In dry run the shift goes to the “To apply” list.
- **Wakes the disks:** When a shift is saved, yes. After a verdict the other languages may be measured again.
- **How to undo it:** “Withdraw your verdict” in “More”, or “Undo” in History for a shift.

<a id="b-rate-wrong"></a>

#### These subtitles are not for this movie

Shows what you can do when people say something else than the subtitles: “Find other subtitles”, “Choose from a list”, “Leave it as it is”. The click itself does nothing yet.

- **When you see it:** On the review page.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

<a id="b-later"></a>

#### I'll decide later

Changes nothing and opens the next file that waits for a review.

- **When you see it:** On the review page.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

[↑ Back to the contents](#contents)

<a id="ch-history"></a>

## 6. Before and after, History, undoing, the “To apply” list

![Before and after: the same clip with the old and the new times of the subtitles](img/change.png)

<details>
<summary>In this chapter</summary>

- The “To apply” list: [Apply / Apply all](#b-apply), [Remove from the list / Clear the list (fixes)](#b-drop)
- Changes: [Undo / Undo despite the changes / Bring back what was undone](#b-undo), [Undo the whole batch](#b-undo-batch), [Undo (a change of settings)](#b-undo-setting), [Approve](#b-approve), [Edit](#b-edit), [Before / After](#b-versions)

</details>

Before every change Napisync copies the original to its own data, outside the library. “History” lists all the changes, newest first, and almost every one can be undone. Changes of settings are there, too.

### The “To apply” list

While dry run is on, “Fix” doesn't save anything. It puts the finished correction on this list, at the top of “History”. When you have looked at it and switched dry run off, press “Apply”. Napisync then measures the file once more, in case it has changed.

### After undoing

Undone subtitles get the state “Ignored”. Otherwise Napisync might correct them again in the next check. If you want them checked, press “Check”.

Undoing works in dry run, too. The library has to be writable for it.

### The “To apply” list

<a id="b-apply"></a>

#### Apply / Apply all

Corrects the file and tests the correction, as “Fix” does. If the file has changed, it is measured again first. A shift you made by hand is saved as it is, if the subtitles haven't changed. “Apply all” does this for the whole list.

- **When you see it:** Next to fixes on the list, when dry run is off.
- **Changes files:** Yes, the subtitle file. The original goes to the backup first.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** [“Undo”](#b-undo) in History, or “Go back to the previous version” in “More”. The original is in the backup.

<a id="b-drop"></a>

#### Remove from the list / Clear the list (fixes)

Takes one fix, or all of them, off the list. The subtitles stay as they are, with the state “Out of sync”.

- **When you see it:** Next to fixes on the list.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Press “Fix” again at the file.

### Changes

<a id="b-undo"></a>

#### Undo / Undo despite the changes / Bring back what was undone

Brings back the file exactly as it was before this change. A window first shows both versions. If a file has several changes, undo the newest one first.

“Undo despite the changes” means that somebody changed the file outside Napisync since then. Their version goes to the backup. “Bring back what was undone” takes an undoing back, and the file is then checked again.

- **When you see it:** In “History” and on the page “Before and after”, as long as the backup exists.
- **Changes files:** Yes, also in dry run. The state becomes “Ignored”.
- **Wakes the disks:** Yes. It writes to the library.
- **How to undo it:** “Bring back what was undone”.

<a id="b-undo-batch"></a>

#### Undo the whole batch

Undoes everything that was changed with one click, for example a whole season after “Fix the certain ones”.

- **When you see it:** Above changes that belong together.
- **Changes files:** Yes, also in dry run.
- **Wakes the disks:** Yes. It writes to the library.
- **How to undo it:** The undoing has a button like this, too.

<a id="b-undo-setting"></a>

#### Undo (a change of settings)

Brings back the settings from before this change. Keys, tokens and notification addresses aren't kept, so they can't come back this way.

- **When you see it:** Next to changes of settings. If the same setting was changed again later, undo the later change first.
- **Changes files:** No. But if it switches dry run off, Napisync may write again. The window warns you.
- **Wakes the disks:** No.
- **How to undo it:** Undo it too, or change the setting.

<a id="b-approve"></a>

#### Approve

Notes that you have looked at this change. The title is no longer marked “Fixed, have a look”. The files stay as they are.

- **When you see it:** On the page “Before and after”, until you press it.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Not needed. You can still undo the change itself.

<a id="b-edit"></a>

#### Edit

Opens the review page, where you can shift the corrected subtitles a little more.

- **When you see it:** On the page “Before and after”.
- **Changes files:** No.
- **Wakes the disks:** Yes, when the clips have to be made.
- **How to undo it:** There is nothing to undo.

<a id="b-versions"></a>

#### Before / After

Shows the video with the old or with the new subtitles.

- **When you see it:** Above the picture on the page “Before and after”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

[↑ Back to the contents](#contents)

<a id="ch-tasks"></a>

## 7. Tasks: order, pausing, stopping

<details>
<summary>In this chapter</summary>

- Buttons: [Pause / Resume background work](#b-pause), [Stop](#b-stop), [Clear the queue](#b-clear-queue), [Delete all (a group of jobs)](#b-clear-lane), [Delete all (human translations)](#b-human-clear), [Delete all (searches in Bazarr)](#b-search-clear), [Next](#b-job-next), [First](#b-first), [Remove (a job)](#b-job-remove)

</details>

Napisync does one job at a time. The rest waits in a queue, in this order:

1. **“Clicked by you”**: single files. They run at any hour.
2. **“Many files at once”**: a season, a title or a selection you clicked. They run at any hour, too.
3. **“Syncing”**: reading lists and looking for new files. Only in the working hours.
4. **“Checking and fixing”**: monitored titles. Only in the working hours.

A new click never interrupts the job that is running. “How long it will take” is a guess based on how long such jobs took lately.

**After a restart** the checks that were waiting go on. Fixes, downloads, translations and cutting CC don't start again by themselves, so that nothing is done twice. Click them again.

### Buttons

<a id="b-pause"></a>

#### Pause / Resume background work

Holds the scans and the scheduled queue until you press “Resume”. The job that is running finishes. What you click yourself still works. A restart ends the pause.

- **When you see it:** On “Tasks” and at the bottom of the menu.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Click it again.

<a id="b-stop"></a>

#### Stop

Ends the running job at its next step. Nothing unfinished is saved, and files that are done stay done.

- **When you see it:** On “Tasks”, while something is running.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Start the job again.

<a id="b-clear-queue"></a>

#### Clear the queue

Removes everything that waits, also the list of human translations to look for. The running job goes on. Scheduled checks of monitored titles come back with the next scan, but what you clicked has to be clicked again.

- **When you see it:** On “Tasks”. It is greyed out when nothing waits.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Click the jobs again.

<a id="b-clear-lane"></a>

#### Delete all (a group of jobs)

“Delete all” removes one whole group from the queue. The buttons with a name and a number, for example “Checking: 12 ✕”, remove only the jobs of that kind.

- **When you see it:** On “Tasks”, next to every group.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Click the jobs again.

<a id="b-human-clear"></a>

#### Delete all (human translations)

Napisync stops looking for human translations, for all files. The present subtitles stay.

- **When you see it:** On “Tasks”, next to “Human translations to look for”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** “Look for human translations” at a season or a title.

<a id="b-search-clear"></a>

#### Delete all (searches in Bazarr)

Takes back all searches in Bazarr that wait for a provider or for the next day's downloads. The present subtitles stay.

- **When you see it:** On “Tasks”, next to “Searches in Bazarr that wait”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** “Look in Bazarr” at the file, a season or a title.

<a id="b-job-next"></a>

#### Next

Moves this job to the very front. It runs next, whatever the working hours and the pause say.

- **When you see it:** On “Tasks”, next to every job that isn't first already.
- **Changes files:** Only if the job itself does.
- **Wakes the disks:** When the job runs, it may.
- **How to undo it:** Move another job to the front.

<a id="b-first"></a>

#### First

Puts everything that waits for this title or season before the other big orders. Single files you click still go ahead of it. The working hours don't hold it any more.

- **When you see it:** Under “How long it will take”, on “Tasks” and on the page of a title, when something else would go before it.
- **Changes files:** Only if the jobs themselves do.
- **Wakes the disks:** When the jobs run, they may.
- **How to undo it:** Press “First” at another title.

<a id="b-job-remove"></a>

#### Remove (a job)

Takes this one job off the queue. The file goes back to the state it had.

- **When you see it:** On “Tasks”, next to every job.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Click the job again.

[↑ Back to the contents](#contents)

<a id="ch-bazarr"></a>

## 8. Bazarr: other subtitles, human and machine translations

<details>
<summary>In this chapter</summary>

- The page “Other subtitles”: [Get the list / Get the list again](#b-offers), [Choose](#b-pick), [The languages at the top](#b-offers-lang)

</details>

Bazarr is a separate program that downloads subtitles. Napisync can use it, when you [connect it](#s-bazarr_url), and measures what it brings.

| You want | Use |
|---|---|
| Any subtitles that fit, without choosing | “Look in Bazarr” |
| To choose yourself | “Other subtitles” |
| A person's translation in place of a machine's | “Look for a human translation” |
| Something, when there is nothing | “Translate from English” |

### What the list says

Under a name on the list you may see:

- **“Napisync has already tried these”** or **“Bazarr has already downloaded these”**. Bazarr's list seldom allows recognising its own earlier downloads, so a missing note doesn't mean that they're new.
- **“The same source as the video”** or **“Another source”**: BluRay, WEB, TV or DVD, by the names of the releases. Subtitles made for the same source fit more often, because the cut is the same. The resolution, 4K and HDR don't change the times. It's a hint, not a promise: two WEB releases can differ, too.
- **“Another version of the film”**, for example Extended. Such subtitles rarely fit.

After a download Napisync compares the words with those of the previous subtitles and tells you when it's the same text. Then only the times are different, or not even those. The file is measured all the same.

### Limits

The services Bazarr asks allow only so many downloads a day. Napisync counts its own and stops at [20](#s-bazarr_daily_limit), if you don't change that. Orders for “Look in Bazarr” and for human translations then wait and go on the next day by themselves. A choice from the list has to be clicked again.

### Human or machine

A machine translation is made by a program such as Google Translate. Napisync recognises it by a note in the file or by Bazarr's history, and says so next to the state. The times are usually right, the words may not be. When many lines are still in English, you see “Part of these subtitles isn't translated”.

### The blacklist

“Look in Bazarr” puts bad subtitles on Bazarr's blacklist, if Bazarr had downloaded them. Napisync can't take them off again; you can do that in Bazarr. Searches that Napisync starts by itself never use the blacklist.

### The page “Other subtitles”

<a id="b-offers"></a>

#### Get the list / Get the list again

Has Bazarr ask all its services what they have for this video. This can take a few minutes, and the list appears by itself. It is forgotten after a restart.

- **When you see it:** On the page “Other subtitles”.
- **Changes files:** No.
- **Wakes the disks:** It may: Bazarr can read the video.
- **How to undo it:** There is nothing to undo.

<a id="b-pick"></a>

#### Choose

Downloads these subtitles and uses them. Napisync measures them and corrects the times if needed. They stay even when the measurement gives no clear answer; the state is then “Needs review”. This is one of the downloads of the day.

- **When you see it:** Next to every item on the list.
- **Changes files:** Yes. The previous subtitles go to the backup. The button works only when dry run is off.
- **Wakes the disks:** Yes. It reads the video from the disk.
- **How to undo it:** [“Undo”](#b-undo) in History, or “Go back to the previous version” in “More”. The original is in the backup.

<a id="b-offers-lang"></a>

#### The languages at the top

Opens the same page for another language.

- **When you see it:** When you have more than one language checked.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

[↑ Back to the contents](#contents)

<a id="ch-cc"></a>

## 9. CC in the picture

<details>
<summary>In this chapter</summary>

- Buttons: [Look for CC in the picture](#b-cc-look), [Cut CC](#b-cc-cut), [Ignore the CC](#b-cc-ignore), [Stop ignoring](#b-cc-heed), [Looks good, delete the original](#b-cc-keep), [Bring back the original](#b-cc-back)

</details>

Some videos, mostly recorded from American television, carry a second set of subtitles hidden in the picture data. They are called closed captions, CC for short. They aren't on the list of subtitles, and some players, for example Jellyfin in a browser, show them on top of the ones you choose. The result is two lines of text over each other.

Napisync looks for them in every check. It reads a few seconds at four places of the video. If there are any, the page of the title says “CC in the picture” and names their language.

Napisync tells the language by the words, because CC have no label that can be relied on. For this it reads up to four minutes of the video. If it says “unknown”, there was too little text, the language isn't one the program knows, or it can't read this kind of CC.

### Cutting them out

**This is the only function that changes a video, and it never starts by itself.** It works for H.264 video in MKV files. It makes a copy without the CC next to the video, checks that everything else is the same, and only then swaps the files. Picture, sound and other subtitles stay as they were.

- It needs as much free space as the video takes, plus 2 GB.
- The original stays in the hidden folder `.subarr-backup` next to the video until you delete it. So one film takes twice the space for a while.
- A video with a second link to the same file (a hardlink, as torrent programs use) is left alone.

Start with a video you could replace. Afterwards watch it and jump around in it. Then choose: “Looks good, delete the original” or “Bring back the original”.

### Buttons

<a id="b-cc-look"></a>

#### Look for CC in the picture

Looks for CC in all files of the selected titles, without measuring the subtitles.

- **When you see it:** In the bar for selected titles.
- **Changes files:** No.
- **Wakes the disks:** Yes. Up to 10 titles right away, more in the working hours.
- **How to undo it:** There is nothing to undo.

<a id="b-cc-cut"></a>

#### Cut CC

Takes the CC out of the video, as described above. With a number: out of all such files of the season or title, one after another.

- **When you see it:** Next to a file with “CC in the picture”, when it can be cut. For seasons and titles when there are at least two. In the bar for selected titles only while the list is filtered by “CC in the picture”.
- **Changes files:** Yes, **the video**. The original stays next to it. The button works only when dry run is off.
- **Wakes the disks:** Yes. It reads and writes the whole video.
- **How to undo it:** “Bring back the original”, as long as you haven't deleted it.

<a id="b-cc-ignore"></a>

#### Ignore the CC

Napisync stops pointing out the CC in this video. The file leaves the filter “CC in the picture”, the weekly report and “Cut CC” for many files. The CC stay in the video, so a player may still show them. When another video takes its place, Napisync looks again.

- **When you see it:** Next to a file with “CC in the picture”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** “Stop ignoring”, in the same place.

<a id="b-cc-heed"></a>

#### Stop ignoring

Points out the CC of this video again.

- **When you see it:** Next to a file with “CC in the picture, ignored”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Press “Ignore the CC” again.

<a id="b-cc-keep"></a>

#### Looks good, delete the original

Deletes the original video that was kept after cutting out the CC, and frees the space. Napisync first looks whether the new video is in its place.

- **When you see it:** After cutting, on the page of the title and in “History”.
- **Changes files:** Yes, it deletes the kept original. The button works only when dry run is off.
- **Wakes the disks:** Yes.
- **How to undo it:** **This can't be undone.**

<a id="b-cc-back"></a>

#### Bring back the original

Puts the original video back. The CC are in the picture again.

- **When you see it:** After cutting, on the page of the title. In “History” the button is “Undo”.
- **Changes files:** Yes, the video.
- **Wakes the disks:** Yes.
- **How to undo it:** Cut the CC out again.

[↑ Back to the contents](#contents)

<a id="ch-settings"></a>

## 10. Settings, section by section

<details>
<summary>In this chapter</summary>

- Buttons used in many places: [Save](#b-save), [Copy](#b-copy), [Cancel / Close](#b-window)
- Appearance and language: [Language of the pages](#s-ui_language), [Theme](#s-theme), [Animations](#s-moves)
- Fixing: writing: [Dry run](#s-dry_run), [Fix timing without asking](#s-auto_fix), [Listen to the whole video when in doubt](#s-listen_whole), [Settle doubtful ones without asking](#s-autopilot), [Monitor new series and movies](#s-monitor_new)
- Fixing: Bazarr: [Look for better subtitles in Bazarr](#s-bazarr_replace), [Add titles to Bazarr when it doesn't have them](#s-bazarr_set_profile), [Language profile in Bazarr](#s-bazarr_profile), [How many subtitles to try per file](#s-bazarr_candidates), [Downloads per day](#s-bazarr_daily_limit)
- Subtitle languages: [Checked languages](#s-languages), [Move up (arrow)](#b-lang-up), [Remove (a language)](#b-lang-remove), [Add a language](#b-lang-add), [Audio that needs no subtitles](#s-home_language), [A file with no language in its name is in the first language on the list](#s-assume_untagged_sidecar), [Trust subtitles from discs (PGS, VobSub)](#s-trust_disc_subs), [Check forced subtitles too](#s-check_forced), [Remove junk codes from files](#s-clean_codes), [Treat anime differently](#s-anime_detect), [Allowed difference when there is only a dub (seconds)](#s-anime_dub_tolerance)
- Connections: [Sonarr: address and API key](#s-sonarr_url), [Radarr: address and API key](#s-radarr_url), [Bazarr: address and API key](#s-bazarr_url), [Jellyfin: address and API key](#s-jellyfin_url), [Plex: address and token](#s-plex_url), [Test](#b-test), [Paths: Sonarr and Radarr](#s-path_mappings), [Paths: Jellyfin and Plex](#s-plex_path_mappings), [Webhooks: addresses and token](#s-webhook_token), [Create a token / Create a new token](#b-hook)
- Schedule: [Days](#s-check_days), [Hours](#s-check_hours), [Time zone](#s-time_zone), [Library scan every (minutes)](#s-scan_interval_min)
- Measuring: when subtitles are in sync: [At most this late (seconds)](#s-accept_late), [At most this early (seconds)](#s-accept_early), [Agreement of the measured spots (seconds)](#s-sync_tolerance)
- Measuring: samples: [Spots checked in a file](#s-check_clips), [Fewest good spots for a result](#s-min_clips), [Length of a sample (seconds)](#s-clip_seconds), [Skip the start and the end (seconds)](#s-skip_edges_sec)
- Measuring: clips for review: [Make the clips ahead of time](#s-clips_auto), [Use at most (MB)](#s-clip_max_mb), [Keep for (days)](#s-clip_max_days), [Delete the clips](#b-clips-clear)
- Measuring: Whisper: [Device](#s-whisper_device), [Engine for checking](#s-speech_engine), [Model for checking](#s-check_model), [CPU threads](#s-cpu_threads), [Free the memory after (idle minutes)](#s-whisper_idle_minutes)
- Backups: [Delete the video backups: Remove](#b-backups-videos), [Delete all backups: Delete all](#b-backups-all)
- Notifications: [Apprise addresses](#s-notify_urls), [Send](#b-notify-test), [Send the report](#s-weekly_report), [Send the report now](#b-report-now), [Messages about single files](#s-notify_events)
- Security: [Login method](#s-auth_method), [Require login](#s-auth_required), [Names of the server](#s-local_names), [Change the account](#s-account), [Change account](#b-account-change), [API key](#s-api_key), [Create a new one](#b-api-key-new)
- Diagnostics: [Run the tests](#b-diagnostics)
- [Variables in the .env file](#ch-env)

</details>

Changes on the “Settings” page count only after you press “Save”. The exceptions are the theme and the animations, and buttons that create or delete something. Every saved change is in “History”, where you can undo it.

A field with the note “Set in the .env file.” can't be changed here. How to change it: [variables in the .env file](#ch-env).

If you aren't sure, leave the defaults. The ones worth looking at in the beginning are the languages, the working hours and, later, “Dry run”.

### Buttons used in many places

<a id="b-save"></a>

#### Save

Saves all sections of the page at once. If a value isn't allowed, nothing is saved, and a message names the field. A number that is too big or too small is changed to the nearest allowed one.

- **When you see it:** Always, at the top of “Settings”.
- **Changes files:** No, but what you allow here decides what Napisync may change later.
- **Wakes the disks:** No.
- **How to undo it:** “Undo” next to the change in “History”.

<a id="b-copy"></a>

#### Copy

Copies the text next to it, or on the “Logs” page all the lines shown.

- **When you see it:** Next to addresses, new keys and tokens, and on “Logs”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

<a id="b-window"></a>

#### Cancel / Close

Closes the window and does nothing. Napisync asks before anything big or permanent. The other button in the window carries it out. The Esc key does the same as “Cancel”.

- **When you see it:** In every window with a question.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

### Appearance and language

<a id="s-ui_language"></a>

#### Language of the pages

The language of the pages, the notifications and the weekly report. The languages of the subtitles are a separate setting.

- **Default:** English.
- **Recommended:** The language you read most easily.
- **Takes effect:** Right after you press “Save”.

<a id="s-theme"></a>

#### Theme

Light or dark pages. “System” does what your phone or computer does.

- **Default:** System.
- **Takes effect:** At once. It is remembered in this browser only.

<a id="s-moves"></a>

#### Animations

Smooth transitions and moving buttons.

- **Default:** on.
- **Off:** The pages change without movement. Try this when an old phone is slow.
- **Depends on:** When your system asks for less motion, there are no animations, whatever you choose here.
- **Takes effect:** At once. It is remembered in this browser only.

### Fixing: writing

<a id="s-dry_run"></a>

#### Dry run

The main lock. While it's on, Napisync changes no file in the library and orders nothing from Bazarr.

- **How it works:** Every place that writes asks this lock right before writing, so jobs that were already in the queue stop at it, too. Only undoing is allowed.
- **Default:** on.
- **Recommended:** On, until you have looked at the results of a few titles and trust them.
- **On:** “Fix” only puts the correction on the “To apply” list. Buttons for Bazarr and for CC are greyed out.
- **Off:** Napisync may save. Nothing changes at that moment: fixes on the list wait for your “Apply”.
- **Depends on:** For saving, `NAPISYNC_MEDIA_MODE=rw` in the .env file is needed as well.
- **Takes effect:** Right after you press “Save”.

<a id="s-auto_fix"></a>

#### Fix timing without asking

Napisync corrects simple cases in monitored titles by itself, after the check that found them.

**How it works:** Simple means:

- the same shift everywhere, at most 30 seconds, or a known mistake in the frame rate
- measured in at least 4 spots, by the sound itself and not by comparing with another language
- the corrected subtitles pass the test at other spots

Everything else gets “Out of sync” and waits for you, unless [“Settle doubtful ones without asking”](#s-autopilot) is on, too. The original is kept, just as with “Fix”.

- **Default:** off.
- **Recommended:** Off. Turn it on when you have fixed a dozen files by hand and were happy with every one.
- **On:** Subtitles are corrected without a click, also after you press “Check” in a monitored title.
- **Off:** Napisync only reports. You press “Fix”.
- **Depends on:** Dry run off, and the title has to be monitored. In dry run nothing goes on the “To apply” list by itself, either.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-listen_whole"></a>

#### Listen to the whole video when in doubt

When a check ends with “Needs review”, “Out of sync” or “Can't be fixed” in a monitored title, Napisync listens to the whole film and compares every line, instead of a few short clips.

**How it works:** It finds things a few clips can't tell:

- any number of parts, when the subtitles were made for another cut
- a different speed and a different cut at the same time
- subtitles in which every line is off by its own amount
- translations, by the corrected subtitles in the language of the film or by the rhythm of speech

The correction is worked out from every other line and tried on the rest. It counts only when enough of those land in their place. Good results are never touched, and nothing is measured again because of it.

- **Default:** on.
- **Recommended:** On.
- **On:** Doubtful files get one more job, after all checks. The film is read from the disk once, in one go. What was heard is kept, so other subtitles for the same film cost no more reading.
- **Off:** Doubtful files wait for you after the usual check.
- **Depends on:** The working hours. Anime is left out.
- **Takes effect:** Within a minute after “Save”, once the queue of checks is empty.

<a id="s-autopilot"></a>

#### Settle doubtful ones without asking

Saves what “Listen to the whole video when in doubt” has found, without a click.

**How it works:** For every doubtful file, in this order:

1. a shift or another speed
2. any number of parts
3. every line on its own
4. other subtitles from Bazarr, when “Look for better subtitles in Bazarr” is on

All corrections are worked out first, and only the one that passes the test is written. What is left goes to “Needs review” with the reason. The same attempt isn't repeated until the files change.

- **Default:** off.
- **Recommended:** Off, until you have fixed a few of these by hand and liked them. Then on.
- **On:** Corrections that are ready already are saved, too, without listening again. When an update of Napisync brings a better way of correcting, files corrected this way are refined once more from what was heard, without reading the films.
- **Off:** The correction waits: you press “Fix”.
- **Depends on:** Dry run off, a monitored title.
- **Takes effect:** Within a minute after “Save”, once the queue of checks is empty.

<a id="s-monitor_new"></a>

#### Monitor new series and movies

Titles that you add to Sonarr or Radarr from now on are monitored from the beginning.

- **How it works:** When a sync finds a title for the first time, it switches monitoring on. The files are checked in the working hours, not at once.
- **Default:** off.
- **Recommended:** Off at first. On, when you want the whole library looked after.
- **On:** Every new title is checked by itself.
- **Off:** You press “Monitor” on the titles you want.
- **Depends on:** Titles that are on the list already don't change. For those use “Select” and “Monitor”.
- **Takes effect:** From the next sync after you press “Save”.

### Fixing: Bazarr

<a id="s-bazarr_replace"></a>

#### Look for better subtitles in Bazarr

When a check of a monitored title ends with “Can't be fixed”, Napisync asks Bazarr for other subtitles by itself.

- **How it works:** It measures what Bazarr brings and keeps the first ones that fit. Otherwise the old ones stay. It never uses the blacklist. Files with “No subtitles” aren't part of this: Bazarr looks for those itself, or you press “Look in Bazarr”. “Out of sync” isn't, either, unless “Settle doubtful ones without asking” is on.
- **Default:** off.
- **Recommended:** Off at first. On, when Bazarr is connected and you trust the results.
- **On:** Wrong subtitles are replaced without a click, within the daily limit.
- **Off:** You press “Look in Bazarr” yourself.
- **Depends on:** A connection to Bazarr, dry run off, a monitored title.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-bazarr_set_profile"></a>

#### Add titles to Bazarr when it doesn't have them

Before a search Napisync makes sure that Bazarr knows the title and has a language profile for it. Without a profile Bazarr can't look for anything.

- **Default:** on.
- **Recommended:** On.
- **On:** A title without a profile gets one. From then on Bazarr also looks for its subtitles by itself. Napisync doesn't take the profile away again.
- **Off:** For titles without a profile the search ends without a result.
- **Depends on:** Works for “Look in Bazarr” and human translations. “Other subtitles” doesn't set a profile.
- **Takes effect:** From the next search after you press “Save”.

<a id="s-bazarr_profile"></a>

#### Language profile in Bazarr

Which profile such titles get: its name or its number in Bazarr.

- **Default:** empty.
- **Recommended:** Empty, if you have one profile.
- **Empty:** Napisync takes a profile with only your language, or else the smallest one that includes it. The same happens when there is no profile of the name you entered.
- **Depends on:** “Add titles to Bazarr when it doesn't have them”.
- **Takes effect:** From the next search after you press “Save”.

<a id="s-bazarr_candidates"></a>

#### How many subtitles to try per file

How many subtitles one search downloads and measures before it gives up.

- **Default:** 3.
- **Allowed:** 1 to 10.
- **Recommended:** 3.
- **More:** A better chance, but each try is one of the downloads of the day and takes a few minutes of measuring.
- **Less:** Quicker, but it gives up sooner.
- **Depends on:** “Downloads per day”.
- **Takes effect:** From the next search after you press “Save”.

<a id="s-bazarr_daily_limit"></a>

#### Downloads per day

How many subtitles Napisync orders through Bazarr in one day, for all files together. What Bazarr downloads by itself isn't counted here.

- **How it works:** The day begins at midnight in your time zone. Orders beyond the limit wait for the next day. Translations don't count.
- **Default:** 20.
- **Allowed:** 1 to 1000.
- **Recommended:** No more than your subtitle services allow. OpenSubtitles gives about 20 a day without a paid account.
- **More:** More in one day, but the services may refuse, and then Bazarr itself goes without, too.
- **Less:** Leaves downloads for Bazarr's own searches.
- **Takes effect:** Right after you press “Save”.

### Subtitle languages

<a id="s-languages"></a>

#### Checked languages

The languages whose subtitles are checked, the most important first. In the first steps the first two are called “First language” and “Second language”.

- **How it works:** The first two are always measured with the sound. Further ones are first compared with those that are already in sync, which is quick, and measured with the sound only if that gives no clear yes.
- **Default:** English only.
- **Recommended:** The languages you really use. If you have English subtitles for most films, English as the second language makes the results for others more certain.
- **More:** Each language makes a check longer. Files that were already checked get the state “Not checked” in the new language, and monitored titles are checked again.
- **Less:** The results of a removed language are hidden, not deleted. The subtitle files stay.
- **Takes effect:** Right after you press “Save”.

<a id="b-lang-up"></a>

#### Move up (arrow)

Moves the language one place up. The order decides which ones are measured with the sound.

- **When you see it:** Next to every language in “Checked languages”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Move another one up. Nothing counts before “Save”.

<a id="b-lang-remove"></a>

#### Remove (a language)

Takes the language off the list. The subtitle files stay on the disk.

- **When you see it:** Next to every language in “Checked languages”. The last one can't be removed.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** “Add a language”. Its results come back.

<a id="b-lang-add"></a>

#### Add a language

Adds the language chosen next to it at the end of the list.

- **When you see it:** Under “Checked languages”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Remove it from the list.

<a id="s-home_language"></a>

#### Audio that needs no subtitles

Your own language. A film in which everybody speaks it needs no subtitles, so it gets the state “Not applicable”.

- **How it works:** The state is given when the title was made in this language, when the video has sound only in it, or when subtitles in it are missing but there is a dub or a voice-over.
- **Default:** None: always check.
- **Recommended:** Your language, if it is also on the list of checked ones.
- **Empty:** Every film is checked, and missing subtitles are always reported.
- **Depends on:** It works only for a language that is on the list of checked ones.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-assume_untagged_sidecar"></a>

#### A file with no language in its name is in the first language on the list

What to do with a file such as `Movie.srt`, whose name doesn't say which language it is.

- **Default:** on.
- **Recommended:** On, if such files really are in your first language. Otherwise give them names such as `Movie.en.srt`.
- **On:** The file is used when a checked language has no file of its own. It counts only for the first language on the list. The others don't use it.
- **Off:** Such files are left out, and the language counts as “No subtitles” if there is nothing else.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-trust_disc_subs"></a>

#### Trust subtitles from discs (PGS, VobSub)

How to treat picture subtitles from Blu-ray and DVD. They have no text, so only the rhythm of the lines can be compared with the speech.

- **Default:** on.
- **Recommended:** On. Such subtitles are nearly always right.
- **On:** They count as good, unless a quick test shows a clear difference.
- **Off:** Whatever the test can't confirm gets “Picture subtitles only” and waits for you.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-check_forced"></a>

#### Check forced subtitles too

Forced subtitles translate only signs and lines in a foreign language. The word “forced” is in their name.

- **Default:** off.
- **Recommended:** Off.
- **On:** They can be chosen for checking. Usually they have too few lines, so the result is often “Needs review”.
- **Off:** They are left out. If a film has only these, it counts as “No subtitles”.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-clean_codes"></a>

#### Remove junk codes from files

Some subtitle files contain codes such as `\h` or `{\i1}` that players show as text. This removes them after a check.

- **How it works:** Only in SRT and VTT files next to the video, in monitored titles. Words and times stay. The original goes to the backup.
- **Default:** off.
- **Recommended:** Off. On, if you see such codes on the screen.
- **On:** **Files change without a click**, also those that are in sync. You can undo it in “History”.
- **Off:** The codes stay in the files.
- **Depends on:** Dry run off.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-anime_detect"></a>

#### Treat anime differently

Subtitles for anime are usually translated from the Japanese, so the words of an English dub don't match them. For anime Napisync compares only times, with the original sound, and leaves out songs and on-screen text.

- **How it works:** A title counts as anime when Sonarr has it as “Anime”, when it has the tag or genre anime, or when it is a Japanese animation.
- **Default:** on.
- **Recommended:** On.
- **Off:** Anime is measured like everything else. Titles you set to “Always anime” stay anime.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-anime_dub_tolerance"></a>

#### Allowed difference when there is only a dub (seconds)

How far the subtitles of an anime may be off when the video has only a dub to compare with.

- **How it works:** The lines of a dub fit the mouths, not the original text, so they differ a little even from good subtitles.
- **Default:** 0.75.
- **Allowed:** 0.1 to 2.0.
- **Recommended:** Leave the default.
- **More:** More files count as in sync, also some that are a little off.
- **Less:** Good subtitles may be called out of sync.
- **Depends on:** Only for titles treated as anime.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

### Connections

<a id="s-sonarr_url"></a>

#### Sonarr: address and API key

Where Napisync finds Sonarr, for example `http://192.168.1.10:8989`, and the key to it. You find the key in Sonarr: Settings → General. Napisync only reads from Sonarr.

- **How it works:** The address and the key belong together: a new address needs its key again, so that a saved key never goes to another server.
- **Default:** empty.
- **Empty:** “Series” stays empty or keeps the old list.
- **Depends on:** Use the address of the server, not `localhost`: inside the container that means Napisync itself.
- **Takes effect:** Right after “Save”: Napisync gets the list of titles.

<a id="s-radarr_url"></a>

#### Radarr: address and API key

The same for Radarr, which has the movies, for example `http://192.168.1.10:7878`.

- **How it works:** The address and the key belong together: a new address needs its key again, so that a saved key never goes to another server.
- **Default:** empty.
- **Empty:** “Movies” stays empty or keeps the old list. One of the two programs is enough.
- **Takes effect:** Right after “Save”: Napisync gets the list of titles.

<a id="s-bazarr_url"></a>

#### Bazarr: address and API key

The connection to Bazarr, for example `http://192.168.1.10:6767`. You find the key in Bazarr: Settings → General → Security.

- **How it works:** The address and the key belong together: a new address needs its key again, so that a saved key never goes to another server.
- **Default:** empty.
- **Empty:** Checking and fixing times work as usual. There is no search for other subtitles and no translation.
- **Takes effect:** Right after you press “Save”.

<a id="s-jellyfin_url"></a>

#### Jellyfin: address and API key

With this Jellyfin hears about new and corrected subtitles, and shows them after about a minute. Descriptions of titles come from Jellyfin, in the language used there.

- **How it works:** The key you create in Jellyfin: Dashboard → API Keys. The address and the key belong together: a new address needs its key again, so that a saved key never goes to another server.
- **Default:** empty.
- **Empty:** Jellyfin finds the subtitles only when it scans the library.
- **Depends on:** If Jellyfin sees the files under other paths, fill in the paths for “Jellyfin and Plex”.
- **Takes effect:** Right after you press “Save”.

<a id="s-plex_url"></a>

#### Plex: address and token

Has Plex scan the folder of a video after its subtitles have changed. The author hasn't tried this with a real Plex.

- **Default:** empty.
- **Empty:** Plex finds the subtitles when it scans the library.
- **Depends on:** The paths for “Jellyfin and Plex”, when Plex sees the files elsewhere.
- **Takes effect:** Right after you press “Save”.

<a id="b-test"></a>

#### Test

Tries the connection with what is in the fields now, before you save it. For Jellyfin it also compares the paths of the files. It saves nothing.

- **When you see it:** Next to the keys of Sonarr, Radarr, Bazarr and Jellyfin.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

<a id="s-path_mappings"></a>

#### Paths: Sonarr and Radarr

Translates paths, when Sonarr or Radarr sees the library in another place than Napisync. One line for each folder: path in Sonarr, `=`, path in Napisync. In the first steps this field is called “Different paths”.

- **How it works:** Example: Sonarr says `/tv/Harbour`, and Napisync has the same folder at `/data/tv/Harbour`. The line is `/tv=/data/tv`. A scan also looks for missing folders by itself and adds a line when it is sure; you then find a note in “Activity”.
- **Default:** empty.
- **Recommended:** Empty. It's best when all programs see the library under the same path.
- **Empty:** Paths are used as Sonarr and Radarr give them.
- **Takes effect:** Right after you press “Save”.

<a id="s-plex_path_mappings"></a>

#### Paths: Jellyfin and Plex

The same for Jellyfin and Plex: path in Sonarr or Radarr, `=`, path in Jellyfin.

- **Default:** empty.
- **Recommended:** Press “Test” at Jellyfin: it says whether the paths agree and what they should be.
- **Empty:** Jellyfin and Plex get the paths of Sonarr and Radarr.
- **Depends on:** Only used when Jellyfin or Plex is connected.
- **Takes effect:** Right after you press “Save”.

<a id="s-webhook_token"></a>

#### Webhooks: addresses and token

With a webhook Sonarr and Radarr tell Napisync about a new file, so it needn't wait for the next scan. The addresses for this are shown here, and the token is the password they have to send.

- **How it works:** In Sonarr and Radarr: Settings → Connect → Webhook. Enter the address, tick On File Import and On File Upgrade, switch on Show Advanced, and add the header `X-Webhook-Token` with the token.
- **Default:** no token.
- **Empty:** Webhooks are refused. New files are found by the scan.
- **Depends on:** New files are still checked only in monitored titles and in the working hours.
- **Takes effect:** At once. You don't need “Save”.

<a id="b-hook"></a>

#### Create a token / Create a new token

Creates the token for webhooks and shows it once. Copy it right away. A new token replaces the old one, which stops working: enter the new one in Sonarr and in Radarr.

- **When you see it:** In “Connections”, under “Webhooks”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** The old token doesn't come back. Create another one.

### Schedule

<a id="s-check_days"></a>

#### Days

On which days Napisync may work by itself.

- **Default:** every day.
- **Recommended:** All days.
- **Off:** On the other days only what you click is done. At least one day has to stay chosen.
- **Depends on:** “Hours”.
- **Takes effect:** Right after you press “Save”.

<a id="s-check_hours"></a>

#### Hours

The working hours: when Napisync may scan and check by itself. For example `10-19`, or `22-6` through the night.

- **How it works:** Measuring uses the processor and wakes the disks, so it stays in these hours. A job that isn't finished when they end stops and starts again in the next window. What you click runs at any hour.
- **Default:** 10-19.
- **Recommended:** Hours when the disks are awake anyway and nobody needs the full power of the server.
- **More:** A longer window: the library is done sooner.
- **Less:** A shorter window: a big library takes longer.
- **Empty:** Napisync may work all day and night.
- **Depends on:** “Days” and “Time zone”.
- **Takes effect:** Right after you press “Save”.

<a id="s-time_zone"></a>

#### Time zone

The zone for the working hours, all times on the pages, the weekly report and the daily limit of downloads.

- **Default:** as on the server.
- **Recommended:** The zone you live in. Next to the field you see what time Napisync thinks it is.
- **Empty:** The zone from `TZ` in the .env file.
- **Takes effect:** Right after you press “Save”.

<a id="s-scan_interval_min"></a>

#### Library scan every (minutes)

How often Napisync looks for new and changed files in monitored titles.

- **How it works:** A scan looks at the names, sizes and dates of files, which wakes the disks. Only files that are new or changed are then measured.
- **Default:** 360.
- **Allowed:** 15 to 10080.
- **Recommended:** 360, which is 6 hours. With webhooks even once a day (1440) is enough.
- **More:** The disks are woken less often, but changes are noticed later.
- **Less:** Changes are noticed sooner, and the disks are woken more often.
- **Depends on:** The scan waits for the working hours.
- **Takes effect:** A shorter time within a minute after “Save”, a longer one after the next scan.

### Measuring: when subtitles are in sync

<a id="s-accept_late"></a>

#### At most this late (seconds)

Subtitles that appear at most this long after the words still count as in sync.

- **Default:** 0.3.
- **Allowed:** 0.1 to 2.0.
- **Recommended:** Leave the default.
- **More:** Fewer files are “Out of sync”, but some lines will visibly lag. A correction is also approved more easily.
- **Less:** More files need fixing. The measurement at one spot is only exact to about 0.2 s, so very low values report errors that aren't there.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-accept_early"></a>

#### At most this early (seconds)

Subtitles that appear at most this long before the words still count as in sync.

- **How it works:** The limit is wider than for late ones, because lines that come a little early are read without trouble. Many good subtitles are made that way.
- **Default:** 0.7.
- **Allowed:** 0.1 to 2.0.
- **Recommended:** Leave the default.
- **More:** Fewer files are “Out of sync”, but the subtitles may give a joke away.
- **Less:** Good subtitles that start a little early may be reported.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-sync_tolerance"></a>

#### Agreement of the measured spots (seconds)

How close the measured spots have to be to each other before Napisync believes that it knows what is wrong.

- **How it works:** Example: 2.0, 2.1 and 1.9 seconds late at three spots agree, so it's a shift of 2 seconds. 2.0, 0.5 and 3.5 don't, so it isn't one. When only the rhythm of speech is compared, the value is at least 0.5.
- **Default:** 0.35.
- **Allowed:** 0.1 to 2.0.
- **Recommended:** Leave the default.
- **More:** More results and fewer reviews, but they are less certain.
- **Less:** More files go to “Needs review”.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

### Measuring: samples

<a id="s-check_clips"></a>

#### Spots checked in a file

At how many places of the video Napisync listens.

- **How it works:** They are spread evenly over the film, where the subtitles have a lot of text. When a place has no speech, it tries another nearby. If the first spots don't show that all is well, it listens at more, up to about three times as many.
- **Default:** 5.
- **Allowed:** 3 to 10.
- **Recommended:** 5.
- **More:** A more certain result, but each check takes longer.
- **Less:** Quicker, but an error in one part of the film is easier to miss. With fewer than 4 good spots nothing counts as certain, so “Fix the certain ones” finds less.
- **Depends on:** “Fewest good spots for a result” can't be higher than this.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-min_clips"></a>

#### Fewest good spots for a result

A spot is good when it could really be measured. With fewer good ones than this the state is “Needs review”.

- **Default:** 3.
- **Allowed:** 2 to 8.
- **Recommended:** 3.
- **More:** Results are more certain, but more files go to review, above all films with little talking.
- **Less:** Fewer reviews, but two spots are little to go by.
- **Depends on:** If it's higher than “Spots checked in a file”, it's lowered when you save.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-clip_seconds"></a>

#### Length of a sample (seconds)

How long Napisync listens at one spot when it compares words.

- **Default:** 30.
- **Allowed:** 15 to 60.
- **Recommended:** 30.
- **More:** More words at each spot, so fewer spots fail, but checks take longer.
- **Less:** Quicker, but there may be too few words to compare.
- **Depends on:** When the sound and the subtitles are in different languages, a sample always has 120 seconds, whatever you enter here.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-skip_edges_sec"></a>

#### Skip the start and the end (seconds)

How much at the beginning and at the end is left out when Napisync chooses its spots. There is mostly music and credits there.

- **How it works:** It's never more than a tenth of the film. In an episode of 20 minutes that is 120 seconds.
- **Default:** 120.
- **Allowed:** 0 to 600.
- **Recommended:** Leave the default.
- **More:** Useful for films with long openings. Errors near the ends are easier to miss.
- **Less:** Napisync also listens close to the ends. 0 leaves nothing out.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

### Measuring: clips for review

<a id="s-clips_auto"></a>

#### Make the clips ahead of time

Makes the clips for the review page right after a check that ends with “Needs review”.

- **Default:** off.
- **Recommended:** On, if you review many files in a row. Otherwise off.
- **On:** “Review” opens at once, but clips are also made for files you never look at.
- **Off:** The clips are made when you press “Review”. You wait a moment, and the disks may wake.
- **Depends on:** The working hours. In titles that aren't monitored it doesn't happen after “Check”.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-clip_max_mb"></a>

#### Use at most (MB)

How much space all clips together may take in Napisync's data.

- **Default:** 1024.
- **Allowed:** 50 to 50000.
- **Recommended:** Leave the default.
- **More:** Older clips stay longer.
- **Less:** Older clips go sooner, the oldest first. They can be made again.
- **Takes effect:** When the next clips are made, or at the daily tidying up.

<a id="s-clip_max_days"></a>

#### Keep for (days)

After so many days clips are deleted. The same goes for saved texts of subtitles from inside videos, which make repeated checks quicker.

- **Default:** 14.
- **Allowed:** 1 to 365.
- **Recommended:** Leave the default.
- **More:** They stay longer and take more space.
- **Less:** They go sooner. They can be made again.
- **Takes effect:** At the daily tidying up.

<a id="b-clips-clear"></a>

#### Delete the clips

Deletes all clips from Napisync's data. The videos in the library aren't touched.

- **When you see it:** In “Measuring and clips”.
- **Changes files:** Only the clips.
- **Wakes the disks:** No.
- **How to undo it:** “Make the clips” makes them again.

### Measuring: Whisper

<a id="s-whisper_device"></a>

#### Device

Whisper is the program that turns speech into words. It can run on the processor (`cpu`) or on an NVIDIA graphics card (`cuda`).

- **How it works:** `auto` takes the card if it finds one, and the processor otherwise.
- **Default:** auto.
- **Recommended:** auto.
- **Depends on:** `cuda` needs a card and an image built for it. Without them checks end with an error.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-speech_engine"></a>

#### Engine for checking

Which program listens to the samples and to whole films when subtitles are checked: Whisper or TinyASR (from Telegram).

- **How it works:** TinyASR knows English, Spanish, Italian, Portuguese, Polish, Czech and Slovak. Other languages, and all writing of subtitles, go to Whisper. When it hears too few words in a part of a film, Whisper `small` listens to that part again.
- **Default:** Whisper.
- **Recommended:** TinyASR on a processor. On 50 films it was several times faster than Whisper `small`, used about 125 MB of memory instead of about 1 GB, and more lines fell into place. Whisper with a graphics card.
- **Depends on:** TinyASR is in the image for processors, not in the one for NVIDIA cards. Changing it doesn't make Napisync check the library again.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-check_model"></a>

#### Model for checking

Which version of Whisper listens to the samples.

- **Default:** small.
- **Recommended:** small. It is already in the image.
- **More:** `medium` and the `large` ones recognise more words, but on a processor they are several times slower and need more memory.
- **Less:** `base` and `tiny` are quicker but hear fewer words, so more files go to review.
- **Depends on:** Any model other than `small` and `base` is downloaded from the internet once, when it is first used.
- **Takes effect:** From the next check after you press “Save”. Results that are already there stay until the file is checked again.

<a id="s-cpu_threads"></a>

#### CPU threads

How many parts of the work Whisper does at the same time.

- **Default:** 0.
- **Allowed:** 0 to 64.
- **Recommended:** 0. Then the number from `NAPISYNC_THREADS` in the .env file counts.
- **More:** It helps only up to the number of cores the container may use. More than that makes it slower.
- **Less:** With 1 checking is slower, and other programs have more power.
- **Depends on:** `NAPISYNC_CPUS` in the .env file.
- **Takes effect:** When Whisper starts the next time, after it has been idle.

<a id="s-whisper_idle_minutes"></a>

#### Free the memory after (idle minutes)

Whisper keeps its model in memory. When there has been nothing to do for so long, it is closed and the memory is free again.

- **Default:** 5.
- **Allowed:** 1 to 240.
- **Recommended:** 5.
- **More:** The next check starts a few seconds sooner, but the memory stays taken.
- **Less:** Memory is free sooner.
- **Takes effect:** Right after you press “Save”.

### Backups

Originals of subtitles lie in the folder `originals` in Napisync's data and are kept until you delete them. “Access to the library” says whether Napisync may write there; it is looked at during scans of monitored titles.

<a id="b-backups-videos"></a>

#### Delete the video backups: Remove

Deletes the originals of videos, for example after “Cut CC”. An original stays when its new video is missing or damaged.

- **When you see it:** In “Backups”, next to “Delete the video backups”.
- **Changes files:** Yes, it deletes the kept originals. The button works only when dry run is off.
- **Wakes the disks:** Yes.
- **How to undo it:** **This can't be undone.**

<a id="b-backups-all"></a>

#### Delete all backups: Delete all

Deletes the originals of all changes: subtitles and videos. After this none of the changes made so far can be undone. The files in the library stay as they are now.

- **When you see it:** In “Backups”, next to “Delete all backups”.
- **Changes files:** Yes, it deletes the kept originals. The button works only when dry run is off.
- **Wakes the disks:** Yes.
- **How to undo it:** **This can't be undone.**

### Notifications

<a id="s-notify_urls"></a>

#### Apprise addresses

Where to send messages: Discord, Telegram, ntfy, e-mail and others. One address per line, in the form of the Apprise program, for example `discord://…`.

- **How it works:** Such an address contains a secret, so after saving you see only its end. Leave such lines as they are. To replace one, delete the line and enter the new address.
- **Default:** empty.
- **Empty:** Nothing is sent, and there is no weekly report.
- **Takes effect:** Right after you press “Save”.

<a id="b-notify-test"></a>

#### Send

Saves the settings and sends a test message to all addresses.

- **When you see it:** Next to “Test message”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** A message that has been sent can't be taken back.

<a id="s-weekly_report"></a>

#### Send the report

On Saturday at 19:00 you get a summary: what was fixed, what waits for you, what is missing. If the server was off then, it comes later, on Sunday at the latest.

- **Default:** on.
- **Recommended:** On.
- **Off:** No report. You can still send one by hand.
- **Depends on:** An address in “Apprise addresses”. It wakes no disks.
- **Takes effect:** Right after you press “Save”.

<a id="b-report-now"></a>

#### Send the report now

Sends the report with the present numbers to the saved addresses.

- **When you see it:** Next to “Report right now”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** A message that has been sent can't be taken back.

<a id="s-notify_events"></a>

#### Messages about single files

Messages that come right away: “Fixed subtitles”, “A file to review”, “A fix that failed”. Each has a switch of its own.

- **Default:** none.
- **Recommended:** Off, or only “A fix that failed”. The weekly report says the rest.
- **On:** One message for each file. While a big library is being checked there can be many.
- **Depends on:** An address in “Apprise addresses”.
- **Takes effect:** Right after you press “Save”.

### Security

<a id="s-auth_method"></a>

#### Login method

How you log in. “Form” is the login page of Napisync. “Browser window (Basic)” is the small window of the browser. “External (reverse proxy)” switches Napisync's own login off.

- **Default:** Form.
- **Recommended:** Form.
- **Depends on:** Choose “External (reverse proxy)” only when another program in front of Napisync checks who comes in and nobody can reach the port directly. Otherwise **anybody in the network gets in**.
- **Takes effect:** Right after you press “Save”.

<a id="s-auth_required"></a>

#### Require login

Whether a login is needed on your home network, too.

- **How it works:** With “Outside the local network” devices at home get in without a password, when they open Napisync by its IP address, a local name such as `nas.lan`, or one of the “Names of the server”.
- **Default:** Always.
- **Recommended:** Always. Otherwise every device at home, also a guest's phone, can change your subtitles and settings.
- **Depends on:** Through a reverse proxy a login is always needed. Without a login, a change of these settings needs the present password under “Change the account”.
- **Takes effect:** Right after you press “Save”.

<a id="s-local_names"></a>

#### Names of the server

Your own names under which you open Napisync at home, separated by commas, for example `napisync.example.com`.

- **How it works:** This protects you from foreign web pages that pretend to be at home. IP addresses and names such as `nas` or `nas.lan` are known without it.
- **Default:** empty.
- **Empty:** Fine for nearly everybody.
- **Depends on:** Only matters with “Outside the local network”.
- **Takes effect:** Right after you press “Save”.

<a id="s-account"></a>

#### Change the account

The name and the password you log in with. The present password is needed for every change here.

- **How it works:** The password is stored in a form from which it can't be read. If you forget it, it can't be shown to you.
- **Default:** None.
- **Recommended:** A long password you don't use anywhere else. At least 8 characters.
- **Takes effect:** With the button “Change account”, not with “Save”.

<a id="b-account-change"></a>

#### Change account

Saves the new name and password. All other browsers have to log in again.

- **When you see it:** In “Security”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Change it once more. The old password isn't kept.

<a id="s-api_key"></a>

#### API key

The key for your own scripts, sent in the header `X-Api-Key`. Whoever has it can do everything in Napisync, without a password.

- **How it works:** Napisync makes a key at the first start. The page shows only its end.
- **Default:** made by itself.
- **Recommended:** If you have no scripts, you don't need it.
- **Takes effect:** At once. You don't need “Save”.

<a id="b-api-key-new"></a>

#### Create a new one

Makes a new API key and shows it once. The old one stops working at once.

- **When you see it:** In “Security”, next to “API key”.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** The old key doesn't come back.

### Diagnostics

<a id="b-diagnostics"></a>

#### Run the tests

Tests whether everything Napisync needs works: ffmpeg, Whisper, the graphics card and the folders of up to three titles. Start here when something doesn't work.

- **When you see it:** In “Diagnostics”.
- **Changes files:** No.
- **Wakes the disks:** Yes. It looks at the folders.
- **How to undo it:** There is nothing to undo.

<a id="ch-env"></a>

### Variables in the .env file

Some things have to be known before Napisync starts, so they aren't on the “Settings” page. They are in the file `.env` next to `docker-compose.yml` on the server.

After a change run `docker compose up -d` in that folder. `docker compose restart` isn't enough: it starts Napisync with the old values. A value from here comes before the one in Settings.

| Variable | Default | Meaning |
|---|---|---|
| `NAPISYNC_DATA` | `/opt/napisync/data` | Required. The folder for Napisync's own data: the database, the originals of changed subtitles, the clips. Put it into your own backups. |
| `NAPISYNC_MEDIA` | `/mnt/media` | Required. The folder with your films and series on the server. Napisync sees it as `/data`. |
| `NAPISYNC_MEDIA_MODE` | `ro` | `ro`: Napisync can only read the library. `rw`: it may also write, when dry run is off. |
| `NAPISYNC_UID` | `1000` | The number of the user Napisync works as. That user has to be able to read the library, and to write there for fixes. |
| `NAPISYNC_GID` | `1000` | The same for the group. |
| `TZ` | `Etc/UTC` | The time zone, for example `Europe/London`. The one in Settings comes first. |
| `NAPISYNC_BIND` | `0.0.0.0` | The address of the server Napisync answers at. `0.0.0.0` means all of them, `127.0.0.1` only the server itself, for example behind a reverse proxy. |
| `NAPISYNC_PORT` | `6465` | The number after the colon in the address of the page. Change it when something else already uses it. |
| `NAPISYNC_CPUS` | `2` | How many processor cores Napisync may use at most. More than 2 make it hardly any faster. More than the computer has, and Docker refuses to start it. |
| `NAPISYNC_MEMORY` | `3g` | How much memory it may use at most. 2 GB is the minimum: with less Whisper may break off. |
| `NAPISYNC_THREADS` | `2` | How many threads Whisper uses, as long as “CPU threads” in Settings is 0. Not more than cores. |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | The address of your reverse proxy, if you have one. Napisync believes only this address about who is visiting. Never enter `*`. |
| `NAPISYNC_LOCAL_NAMES` | empty | The same as [“Names of the server”](#s-local_names) in Settings. Needed here only when you want to create the account under such a name. |
| `SONARR_URL` | empty | The address of Sonarr, instead of the field in Settings. |
| `SONARR_API_KEY` | empty | The key of Sonarr. |
| `RADARR_URL` | empty | The address of Radarr. |
| `RADARR_API_KEY` | empty | The key of Radarr. |
| `BAZARR_URL` | empty | The address of Bazarr. |
| `BAZARR_API_KEY` | empty | The key of Bazarr. |
| `JELLYFIN_URL` | empty | The address of Jellyfin. |
| `JELLYFIN_API_KEY` | empty | The key of Jellyfin. |

[↑ Back to the contents](#contents)

<a id="ch-account"></a>

## 11. Account, messages and warnings

<details>
<summary>In this chapter</summary>

- Buttons: [Save and continue](#b-setup), [Log in](#b-login), [Log out](#b-logout), [Menu](#b-menu), [The lists by state](#b-tab), [Remove them from Napisync](#b-confirm-gone), [Read the list anew](#b-confirm-new), [Back to Napisync](#b-error-back)

</details>

Napisync has one account. You create it at the first start. After 5 wrong passwords in 5 minutes it asks you to wait. A login lasts 30 days in one browser.

### Where to look when something is wrong

- **“Activity”** says in plain sentences what Napisync has done and what failed.
- **“Logs”** has the technical details since the last start. Keys and passwords are hidden there.
- **“Diagnostics”** in Settings tests the most important parts.

### Warnings at the top of the page

- **“Library unavailable: the folder”**: the disk or the network share isn't there. Jobs wait, the results stay, and nothing counts as deleted. Napisync goes on by itself when the folder answers again.
- **“no longer lists”**: Sonarr or Radarr suddenly knows far fewer titles. That is mostly a fault there, so Napisync removes nothing until you confirm.
- **“has other titles under the numbers”**: Sonarr or Radarr was probably installed anew, or the address is wrong.

### Messages you may meet

- **“Switch dry run off first”**: the button would change files, and [dry run](#ch-dryrun) is on.
- **“The page is out of date. Reload it and try again.”**: the page has been open for long. Reload it.
- **“The present password is wrong.”**: enter it under “Change the account” in Settings.
- **“can't write next to the video”**: the library is read-only. See [Letting it save fixes](#ch-writing).

### Buttons

<a id="b-setup"></a>

#### Save and continue

Creates the account, logs you in and opens the first steps.

- **When you see it:** Only once, at the first start.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** You can change the account in Settings.

<a id="b-login"></a>

#### Log in

Opens Napisync for this browser.

- **When you see it:** On the login page.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** “Log out”.

<a id="b-logout"></a>

#### Log out

Logs you out, in all browsers at once.

- **When you see it:** At the bottom of the menu, when you log in with the form.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Log in again.

<a id="b-menu"></a>

#### Menu

Shows or hides the menu.

- **When you see it:** At the top left, and on a phone also at the bottom right.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** Click it again.

<a id="b-tab"></a>

#### The lists by state

Switches between the lists: “Out of sync”, “No subtitles”, “Needs review”, “Being replaced”, “Fixed”. The numbers say how many subtitles are on each.

- **When you see it:** At the top of these lists.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

<a id="b-confirm-gone"></a>

#### Remove them from Napisync

Confirms that the missing titles are really gone from Sonarr or Radarr. Napisync forgets them and their results.

- **When you see it:** In the warning “no longer lists”.
- **Changes files:** No. The files on the disk stay.
- **Wakes the disks:** No.
- **How to undo it:** The results can't be brought back. If the titles return to Sonarr or Radarr, they have to be checked again.

<a id="b-confirm-new"></a>

#### Read the list anew

Takes the new list from Sonarr or Radarr. Napisync forgets the results of the titles whose numbers changed, and which of them it monitored.

- **When you see it:** In the warning “has other titles under the numbers”.
- **Changes files:** No. Earlier changes can still be undone.
- **Wakes the disks:** No.
- **How to undo it:** The results can't be brought back. First make sure that the address in Settings is right.

<a id="b-error-back"></a>

#### Back to Napisync

Leaves the page with an error and opens the list of series.

- **When you see it:** When something went wrong on a page.
- **Changes files:** No.
- **Wakes the disks:** No.
- **How to undo it:** There is nothing to undo.

[↑ Back to the contents](#contents)

<a id="ch-final"></a>

## 12. What can't be undone

Nearly everything can be undone in “History”. These things can't:

- **Deleting the original of a video**, with “Looks good, delete the original” or “Delete the video backups”.
- **Deleting all backups** in Settings. After that no earlier change can be undone.
- **An entry on Bazarr's blacklist** after “Look in Bazarr”. Napisync can't remove it, but you can do it in Bazarr.
- **A language profile** that Napisync gave to a title in Bazarr. You can change it in Bazarr.
- **Downloads of the day** that have been used up.
- **Notifications** that have been sent.
- **Old keys, tokens and passwords** after you have made new ones. Create new ones again.
- **Results of titles** you removed with “Remove them from Napisync” or “Read the list anew”. The files stay, and you can check them again.

Napisync's backups are no protection against a broken disk. Make your own copy of the library and of the folder from `NAPISYNC_DATA`.

[↑ Back to the contents](#contents)
