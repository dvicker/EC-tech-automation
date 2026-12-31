# Old File Cleanup

A small Python script that deletes old files from a set of folders. It was built to keep OBS recordings from filling up a Mac's drive, but it works for any folder of files that should expire after some number of days.

- Folders to clean, file age, and file types are all configurable
- Safe by default: has a dry-run mode, skips hidden files and symlinks, and refuses to run on `/` or your home folder
- No dependencies beyond Python 3's standard library
- Logs every action to a rotating log file
- Runs on a schedule via `launchd` (recommended on macOS) or `cron`

## Contents

| File | Purpose |
| --- | --- |
| `cleanup_old_files.py` | The cleanup script |
| `obs_cleanup.json` | Example configuration (folders, age, file types) |
| `README.md` | This file |

## Requirements

- macOS (the script itself works anywhere Python 3 runs; the scheduling instructions below are for macOS)
- Python 3 (`/usr/bin/python3` is included with the Xcode Command Line Tools; run `python3 --version` to check)

## Quick start

1. Clone the repo somewhere permanent, for example `~/scripts/old-file-cleanup`. Scheduled jobs point at this path, so don't move it later without updating the schedule.
2. Make the script executable:
   ```bash
   chmod +x cleanup_old_files.py
   ```
3. Edit `obs_cleanup.json` with your folders, age, and file types.
4. Run a dry run and check the output. Nothing is deleted in this mode:
   ```bash
   ./cleanup_old_files.py --config obs_cleanup.json --dry-run
   ```
5. When the dry run lists exactly what you expect, run it for real by dropping `--dry-run`, then set up the schedule (see below).

## Configuration

Settings come from a JSON config file, command-line flags, or both. **Command-line flags override the config file.**

### Config file

```json
{
  "folders": ["~/Movies/OBS", "/Volumes/Media/Streams"],
  "days": 30,
  "extensions": ["mkv", "mp4", "mov", "flv", "ts"],
  "recursive": false,
  "remove_empty_dirs": false
}
```

| Key | Type | Required | Description |
| --- | --- | --- | --- |
| `folders` | list of strings | yes | Folders to clean. `~` is expanded to your home folder. |
| `days` | number | yes | Delete files last modified more than this many days ago. |
| `extensions` | list of strings | no | Only delete files with these extensions (case-insensitive, with or without a leading dot). Leave empty or omit to match **all** files. |
| `recursive` | true/false | no | Also look inside subfolders. Default `false`. |
| `remove_empty_dirs` | true/false | no | After deleting, remove subfolders left empty. Only applies when `recursive` is `true`. Default `false`. |

### Command-line flags

| Flag | Description |
| --- | --- |
| `--config PATH` | Path to the JSON config file |
| `--folder PATH` | Folder to clean. Repeat for multiple folders. |
| `--days N` | Delete files older than N days |
| `--ext EXT` | Only delete files with this extension. Repeat for multiple. |
| `--recursive` | Also look in subfolders |
| `--remove-empty-dirs` | Remove subfolders left empty (requires `--recursive`) |
| `--dry-run` | Show what would be deleted without deleting anything |
| `--log PATH` | Log file location (default `~/Library/Logs/cleanup_old_files.log`) |

### Examples

```bash
# Preview using the config file
./cleanup_old_files.py --config obs_cleanup.json --dry-run

# No config file: everything on the command line
./cleanup_old_files.py --folder ~/Movies/OBS --days 14 --ext mkv --ext mp4

# Use the config file but override the age
./cleanup_old_files.py --config obs_cleanup.json --days 7
```

## Scheduling

### Option 1: launchd (recommended)

`launchd` is the native macOS scheduler. Unlike cron, if the Mac is asleep at the scheduled time, the job runs when it wakes up.

1. Create `~/Library/LaunchAgents/com.user.obscleanup.plist` with the following contents, replacing `YOURNAME` and the paths with your own:

   ```xml
   <?xml version="1.0" encoding="UTF-8"?>
   <!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
   <plist version="1.0">
   <dict>
     <key>Label</key><string>com.user.obscleanup</string>
     <key>ProgramArguments</key>
     <array>
       <string>/usr/bin/python3</string>
       <string>/Users/YOURNAME/scripts/old-file-cleanup/cleanup_old_files.py</string>
       <string>--config</string>
       <string>/Users/YOURNAME/scripts/old-file-cleanup/obs_cleanup.json</string>
     </array>
     <key>StartCalendarInterval</key>
     <dict>
       <key>Weekday</key><integer>0</integer>
       <key>Hour</key><integer>3</integer>
       <key>Minute</key><integer>0</integer>
     </dict>
   </dict>
   </plist>
   ```

   The schedule above is every Sunday at 3:00 AM. `Weekday` runs from 0 (Sunday) to 6 (Saturday). Remove the `Weekday` key to run daily instead.

   Use absolute paths in the plist. `launchd` does not expand `~`.

2. Load the job:
   ```bash
   launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.user.obscleanup.plist
   ```

3. To test it immediately without waiting for the schedule:
   ```bash
   launchctl kickstart gui/$(id -u)/com.user.obscleanup
   ```

4. To change the schedule, edit the plist, then unload and reload:
   ```bash
   launchctl bootout gui/$(id -u)/com.user.obscleanup
   launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.user.obscleanup.plist
   ```

5. To remove the job entirely, run the `bootout` command above and delete the plist.

### Option 2: cron

Run `crontab -e` and add a line like this (every Sunday at 3:00 AM):

```cron
0 3 * * 0 /usr/bin/python3 $HOME/scripts/old-file-cleanup/cleanup_old_files.py --config $HOME/scripts/old-file-cleanup/obs_cleanup.json
```

The five fields are minute, hour, day of month, month, and day of week. Cron does not run missed jobs, so if the Mac is asleep at that time, that week's run is skipped.

## Permissions on macOS

macOS may block scheduled jobs from reading protected locations such as `~/Movies` or external drives. If the log shows permission errors:

1. Open **System Settings → Privacy & Security → Full Disk Access**.
2. Add `/usr/bin/python3` (and `/usr/sbin/cron` if you use cron).

If `/usr/bin/python3` doesn't appear in the file picker, press `Cmd+Shift+G` and type the path.

## Logs

Every run is logged, including each deleted file and its size, to:

```
~/Library/Logs/cleanup_old_files.log
```

The log rotates at about 1 MB and keeps three old copies. Change the location with `--log`. A run ends with a summary line, for example:

```
Done: 4 file(s), freed 38.2 GB, 0 error(s)
```

The script exits with status `1` if any file couldn't be processed, and `0` otherwise.

## How it decides what to delete

A file is deleted only if **all** of these are true:

- It is a regular file inside one of the configured folders (and subfolders, if `recursive` is on)
- Its last-modified time is older than `days` days
- Its extension matches `extensions`, if any are configured
- Its name does not start with `.` (hidden files such as `.DS_Store` are skipped)
- It is not a symlink

Age is based on modification time, so a file OBS is still writing to will not be deleted. The script also refuses to run on `/` or your home folder directly.

**Deletion is permanent.** Files are removed, not moved to the Trash. Always check a new configuration with `--dry-run` first.

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| Nothing is deleted | Files are newer than `days`, extensions don't match, or the folder path is wrong. Run with `--dry-run` and read the output and log. |
| `Operation not permitted` in the log | Grant Full Disk Access (see above). |
| Scheduled job never runs | Check that the plist paths are absolute and run `launchctl list \| grep obscleanup`. For cron, check that the Mac was awake at the scheduled time. |
| External drive folder is skipped | The drive wasn't mounted at run time. The log will say `Skipping (not a folder)`. |
| `Error reading config` | The JSON is malformed. Check for trailing commas and missing quotes. |

## Notes for the repo

- `obs_cleanup.json` contains machine-specific paths. If you share the repo or use it on several Macs, consider committing it as `obs_cleanup.example.json` and adding the real config to `.gitignore`.
