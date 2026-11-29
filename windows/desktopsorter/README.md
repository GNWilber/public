# Windows Desktop Sorter (`windows/desktopsorter/`)

Standalone Windows utility that arranges desktop icons cleanly on the **primary monitor** (multi-monitor aware).

This tool is **Windows-only** and intentionally **not part of `gntools`** — it is meant to run automatically at Windows startup.

## Why C++?

`desktopsorter.cpp` talks directly to Windows Explorer's native COM shell interfaces (`IShellWindows`, `IShellBrowser`, `IFolderView`, `IFolderView2`, `IShellFolder`, `PITEMID_CHILD`, and `SelectAndPositionItems`). Keeping it in C++ produces a tiny (~40 KB), zero-dependency native executable that launches instantaneously at login without needing Python or fragile `pywin32`/`comtypes` wrappers.

## Sorting Order

Icons are placed top-to-bottom, left-to-right on the primary monitor's work area in this exact order:

1. **Recycle Bin**
2. **Shortcuts** (`.lnk`, `.url`, and shell links) — alphabetical
3. **Folders** — alphabetical
4. **Files** — grouped alphabetically by file extension, then alphabetical by display name

Auto-Arrange is disabled automatically if enabled, because Explorer ignores custom icon coordinates while Auto-Arrange is active.

## Adding to Windows Startup

### Option A: Windows Startup Folder (Recommended & Simplest)

1. Press **`Win + R`**, type `shell:startup`, and press **Enter**.
2. Right-click inside the Startup folder -> **New -> Shortcut**.
3. Browse to:
   ```text
   C:\Users\<YourUser>\Documents\Git\public\windows\desktopsorter\desktopsorter.exe
   ```
4. Name it `Desktop Sorter` and click **Finish**.
5. *(Optional)* Right-click the shortcut -> **Properties** -> set **Run** to **Minimized** so the console window doesn't flash prominently.

### Option B: Task Scheduler (with 5-second login delay)

If Explorer occasionally finishes loading after the Startup folder runs:

1. Open **Task Scheduler** -> **Create Basic Task...**
2. Trigger: **When I log on**.
3. Action: **Start a program** -> select `desktopsorter.exe`.
4. Open the task's **Properties -> Triggers -> Edit** and check **Delay task for: 5 seconds** (or 10 seconds).

## Building from Source (Optional)

A precompiled `desktopsorter.exe` is already included. If you modify `desktopsorter.cpp`, recompile with either:

- **Visual Studio Developer Command Prompt (MSVC)**:
  ```bat
  cl /EHsc /O2 desktopsorter.cpp ole32.lib shlwapi.lib shell32.lib user32.lib
  ```
- **MinGW-w64 (`g++`)**:
  ```bash
  g++ -O2 -municode desktopsorter.cpp -o desktopsorter.exe -lole32 -lshlwapi -lshell32 -luser32
  ```
