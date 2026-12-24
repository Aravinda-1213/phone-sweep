<p align="center"><img src="docs/banner.png" alt="Phone Sweep: see everything on your Android phone, day by day. Then clear it out from your laptop."></p>

<p align="center">
  <img src="https://img.shields.io/badge/runs_on-Windows_10_%2F_11-161819" alt="Runs on Windows 10 and 11">
  <img src="https://img.shields.io/badge/phone-Android-161819" alt="For Android phones">
  <img src="https://img.shields.io/badge/python-3.11+-161819" alt="Python 3.11 or newer">
  <img src="https://img.shields.io/badge/license-MIT-ffc21a" alt="MIT license">
</p>

Your phone is full, and there are years of photos, videos and downloads on it. Going through them on a small screen takes forever.

Phone Sweep shows all of it on your laptop, grouped by day. Drag a box over what you want, then upload it to Google Drive, save it to the laptop, or delete it.

![Dragging over photos, uploading them to a new Drive folder, then queueing another set](docs/demo.gif)

## What it does

- **Shows real previews, by day.** Each day is split into photos, videos you recorded, downloaded videos, documents and other files.
- **Selects by dragging.** Start on a photo or on empty space and pull a box over the files you want.
- **Finds what takes the most space.** Sort the whole phone from largest to smallest, or show only videos.
- **Uploads to Google Drive.** Pick a folder or create one. Then keep the files on the phone, or have them deleted once they are safely in Drive.
- **Saves to your laptop.** With the same choice: keep or delete.
- **Works while you work.** Uploads wait in a queue. Queued files leave the screen, so you can carry on choosing the next set.
- **Finds duplicates.** Identical copies are shown side by side with the extras already ticked.

**The photos in these pictures are computer-made samples.**

---

## Set it up (once, about 10 minutes)

You need a Windows 10 or 11 laptop, an Android phone, and a USB cable that can carry data. Some cheap cables only charge.

### Step 1. Download Phone Sweep

1. Click **[Download Phone Sweep](../../archive/refs/heads/main.zip)**. A ZIP file is saved, usually in your *Downloads* folder.
2. Right-click the ZIP file and choose **Extract All**, then **Extract**.
3. Open the new folder. Keep going into it until you see a file called **1 - Setup**.

### Step 2. Install what it needs

1. Double-click **1 - Setup**.
2. If Windows says *"Windows protected your PC"*, click **More info**, then **Run anyway**. Windows shows this for most small free programs.
3. A black window opens and installs three free programs. If Windows asks for permission, click **Yes**.
4. When it says *Setup finished*, close the window.

### Step 3. Let your phone talk to the laptop

This turns on a setting called **USB debugging**. The names differ a little between phone brands.

1. On the phone, open **Settings**, then **About phone**.
2. Find **Build number** and tap it **7 times**. The phone says you are now a developer. (On some phones it is inside *Software information*. On Xiaomi, tap *OS version* or *MIUI version* instead.)
3. Go back to **Settings** and search for **Developer options**. Open it.
4. Turn on **USB debugging** and tap **OK**.

Setup is done.

---

## Use it

### Start

1. Connect the phone to the laptop with the cable, and **unlock the phone**.
2. Double-click **2 - Start Phone Sweep**.
3. The first time, the phone asks *"Allow USB debugging?"* Tick **Always allow from this computer** and tap **Allow**.
4. Your browser opens and shows your files.

> [!IMPORTANT]
> A black window also opens. **Keep it open** while you use Phone Sweep. Closing it stops everything. When you are finished, close it.

### Find things

| I want to... | Do this |
|---|---|
| See one month | Click the month on the left. The bar under it shows how much space it takes. |
| See the biggest files on the phone | Set **Sort** to **Largest first** |
| See only videos, photos or documents | Click that name at the top |
| Look at a file properly | Click its picture. The arrow keys move to the next one. |
| Open a document | Click it, then click **Open on laptop** |

### Select things

- **One file:** click the circle in its corner.
- **Many files:** hold the left mouse button, drag over them, and let go. You can start on a photo or on empty space. Drag to the bottom edge and the page scrolls by itself.
- **A whole day:** tick **Select whole day**.
- **Changed your mind:** click **Untick all** at the bottom.

![A box being dragged over photos](docs/drag-select.png)

A dark bar appears at the bottom. It shows how many files are selected and has three buttons.

### Upload to Google Drive

The first time, do [Connect Google Drive](#connect-google-drive-once) below. After that:

1. Select your files and click **Google Drive…**
2. Click through your folders to where the files should go. To make a new folder, type its name and click **Create folder**.
3. Choose what happens afterwards:
   - **Keep on phone** only uploads a copy.
   - **Delete from phone** frees the space once each file is confirmed in Drive.
4. Click the **Upload** button.

![Choosing a Drive folder and whether to delete afterwards](docs/drive.png)

### Save to the laptop

1. Select your files and click **Save to laptop…**
2. Click **Change folder** if you want them somewhere else.
3. Choose **Keep on phone** or **Delete from phone**, then click **Save**.

### Carry on while it uploads

You do not have to wait. Files you send leave the screen, and your selection starts again from zero. Pick the next set and send that too; it waits its turn.

Click **Activity** to see progress, stop an upload, or see files that failed.

**Delete…** only affects what is selected now. It never touches files that are waiting or uploading.

![One set finished, the next one uploading, and a third being chosen](docs/queue.png)

### Delete

Select files, click **Delete…**, check the list, and click **Delete for good**.

> [!WARNING]
> There is no undo and no recycle bin. If you are not sure, upload or save the files first.

### Clear out duplicates

1. Click **Find duplicates** and wait. On a full phone this can take a few minutes.
2. Identical copies appear together. The extra copies are already ticked and the one to keep is not.
3. Look through them, then click **Delete…**

![Duplicate photos, with the extra copies ticked](docs/duplicates.png)

---

## Connect Google Drive (once)

Skip this if you only want to save to the laptop or delete.

Google asks every small free program to use its own "key". Making one is free and takes about 10 minutes. It is the longest part, and you do it only once. Google changes the look of these pages now and then, so a button may have a slightly different name.

**Make the key**

1. Open the [Google Drive API page](https://console.cloud.google.com/apis/library/drive.googleapis.com) and sign in with your Google account.
2. If it asks for a project, click **Create project**, name it `Phone Sweep`, and click **Create**.
3. Click **Enable**.
4. Open the [consent screen page](https://console.cloud.google.com/auth/overview) and click **Get started**. Enter `Phone Sweep` as the app name and your own email wherever it asks for one. Choose **External**, and finish.
5. Open **Audience**. Under **Test users**, click **Add users** and add the Gmail address whose Drive you want to use.
6. Open **Clients**, then **Create client**. Choose **Desktop app** and click **Create**.
7. Google shows a **Client ID** and a **Client secret**. Copy both somewhere safe. Treat the secret like a password.

**Sign in**

1. In Phone Sweep, select a file and click **Google Drive…** The sign-in form opens. If you see an account list instead, click **Add account**.
2. Type a short name, such as `personal`. Paste the Client ID and Client secret if it asks for them.
3. Click **Sign in with Google**. A browser tab opens. Choose your account.
4. If it says *"Google hasn't verified this app"*, click **Advanced**, then **Go to Phone Sweep**. The app it means is the one you just made.
5. Allow access, wait for *Success*, and go back to the Phone Sweep tab.

> [!TIP]
> Google may end the sign-in after about 7 days while your project is in *Testing*. When that happens, click **Log in again**. To avoid it, open **Audience** on the Google page and click **Publish app**.

---

## If something goes wrong

| Problem | Try this |
|---|---|
| The black window says *Waiting for the phone* | Unlock the phone and look for the *Allow* question. Check that USB debugging is on. Try another cable or USB port. |
| The *Allow* question never appears | Unplug the cable, turn USB debugging off and on, and plug it back in. |
| *Python is missing* or *adb is missing* | Run **1 - Setup** again, close every black window, then start again. |
| No files are shown | Unlock the phone, close the black window, and start again. |
| Google says *Access blocked* | Add that Gmail address under **Audience → Test users** (step 5 above). |
| *This login has expired* | Click **Log in again**. |
| *Google Drive is full* | Free Google accounts have 15 GB. Files that did not fit are still on your phone. |
| A photo or video shows only letters such as HEIC or MP4 | The browser cannot show that type. Use **Open on laptop**. |
| New photos are missing | The list is read at the start. Close the black window and start again. |
| Deleted photos still show in the phone's gallery | The gallery is showing an old list. Restart the phone. |

## Is it safe?

**It never deletes a file from your phone until it is sure the copy is safe.** Say you upload a beach photo and choose **Delete from phone**:

1. It uploads the photo to your Drive folder.
2. It looks in Drive and checks: is the photo really there, and is it exactly the same?
3. **If yes**, it deletes the photo from your phone.
4. **If no**, it leaves the photo on your phone.

So if the internet stops or your Drive gets full halfway, you do not lose anything. Click **Activity** to see which files did not make it. **Save to laptop** works the same way, but checks your laptop folder.

The red **Delete…** button is different. It deletes straight away and does not save a copy anywhere.

**It never overwrites.** If a different file has the same name, yours is saved as `name (2)`.

**Your files stay yours.** Phone Sweep runs on your laptop, and only your laptop can open its page. There is no Phone Sweep server or account, and no tracking. Files go only to the folder you choose. Your Google sign-in is stored on your laptop by [rclone](https://rclone.org).

**Things to know**

- If the phone's gallery syncs to a cloud such as Google Photos, deleting a photo may delete the synced copy too.
- Deleted WhatsApp files no longer open from the chat.
- After you move files to Drive, that may be your only copy.
- Turn USB debugging off when you are finished.
- Try it with two or three files first, so you can see how it works.

## What it does not do

- iPhones, Mac and Linux are not supported.
- SD cards, and the private folders of apps, are not shown.
- Similar or blurry photos are not detected, only identical files of 50 KB or more.
- The queue is not remembered after the black window is closed. Anything unfinished stays on the phone.

---

## For developers

Python standard library and plain JavaScript, with no build step and no packages to install. [adb](https://developer.android.com/tools/adb) talks to the phone and [rclone](https://rclone.org) talks to Drive.

| Path | What it is |
|---|---|
| `phone_sweep.py` | Reads the phone, runs the queue, and serves the page on `127.0.0.1` |
| `web/` | The page: `index.html`, `style.css`, `app.js` |
| `tests/test_phone_sweep.py` | Checks the copy, verify and delete rules on a fake phone. No phone needed. |

To run the test you need Git for Windows and rclone. If Git is in an unusual place, set `GIT_BASH` to the folder that has `bash.exe`.

```
python tests/test_phone_sweep.py
```

The page address contains a random key that changes on every start, so other websites cannot reach it.

Released under the [MIT license](LICENSE).
