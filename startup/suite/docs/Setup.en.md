# ActiveStartupSuite • recommended setup for AE 1.6.1170

Local test candidate. Keep an independent backup of your saves (both ESS and SKSE files) and mod configuration. Do not redistribute this kit. It has not been cleared for public release.

**Save warning.** In 1.2.1.9 tests, NPC transform records for HeelsFix and HeightSizeFix in RaceMenu co-saves differed from both stock runs. Sampled MCM settings persisted. The cause and long-term effects are unknown. Use a separate profile and a copy of your save. Do not overwrite your main save. Restore only reverts the MO2 files. If needed, disable the core, restore MO2, then recover the original ESS/SKSE pair and settings from your own backup.

## Before you start

- The core needs Skyrim 1.6.1170, SKSE 2.2.8, Address Library for 1.6.1170 and Visual C++ v14 x64 14.50 or newer.
- The full setup also needs the tested MO2 2.5.2 + USVFS alpha.9 binaries, Visual C++ v14 x86 14.44 or newer, and Windows PowerShell 5.1 or later. Exact hashes are checked. The five root files affect **every profile and tool in this MO2 installation**.
- If you already use the standalone USVFS option, restore its originals with its own manager first.

## Install

1. Extract the outer archive outside MO2. Close MO2, the game and tools. Only work on an instance you have exclusive access to.
2. Run **Start.cmd**, choose ModOrganizer.exe and select **Install recommended**. Check for 5/5. The originals stay in Startup-backup-252-alpha9 beside MO2. If the files are unsupported, leave them alone and use the core alone. If your computer blocks scripts, do not change system security settings to run this test.
3. Choose **Show mod ZIP**. In MO2, disable the previous ActiveStartupSuite and install **Install-in-MO2.zip** as a new mod. Enable it on the left. Check the Data tab for SKSE/Plugins/ActiveStartupSuite.dll and its INI. Never install the outer archive as a mod.
4. Keep the original OAR, PGLite and Modex. The core skips overlapping modules if it sees FasterSaveAndStartupLoading, PluginFileMap, EnableParentIndex or AsyncShaderStartup DLLs. Check for duplicates if you renamed any DLL.
5. Launch SKSE as usual. Compare enabled plugins, MCM settings and inventory with a known save. If anything looks wrong, quit without saving. Startup speed varies. A hang was observed in a separate plugin initialization window during one diagnostic run. Tool compatibility and long play sessions remain unverified.

## Update or remove

Disable the core in MO2, close MO2 and all tools, run **Start.cmd**, select the same executable and choose **Restore originals**. Check for 0/5. Restore before updating MO2. If you see a partial count, restore before launching. Keep the backup. Unknown files and mismatched backups require manual review.
