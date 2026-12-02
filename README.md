# 知我 · KNOWME

![KNOWME application icon](assets/knowme-app-512x512.png)

**PERSONAL KNOWLEDGE & MEMORY SYSTEM**

让信息成为记忆，让记忆成为理解。

A digital home for everything about you.

KNOWME is a personal knowledge and memory workspace based on AFFiNE. This repository contains the KNOWME source patch and brand assets for the official AFFiNE v0.27.4 source tree. It does not redistribute the complete AFFiNE source archive.

## Included

- A persistent AI dock integrated into the AFFiNE application shell.
- A local desktop workspace with no account sign-in and a local profile for choosing an avatar and display name.
- Personal AI credentials stored with Electron `safeStorage`.
- Automatic API protocol detection and model discovery for OpenAI-compatible, Anthropic Messages, and Google Gemini endpoints.
- Streaming chat using the selected provider protocol.
- Local AI sessions with history search, saved memories, and links back to source conversations.
- AFFiNE editor actions backed by the configured model, including document editing and editable mind maps in Edgeless.
- A return control when opening a canvas card in Page Mode. Returning to the canvas restores its previous position and zoom.
- A local folder catalog with change watching, text indexing, Office Open XML extraction, duplicate detection, batch AI metadata, keyword relationships, source-aware chat retrieval, and optional OpenAI-compatible Embedding search.
- A traceable personal memory store with source quotes, confirmed, inferred, unverified, and conflict states, optimistic edits, and history.
- A separate Android collector prototype with offline inbox storage, content hashing, Android share intents, multi-file selection, text, links, images, documents, and voice capture.
- KNOWME app and assistant identity assets.

The folder catalog extracts Markdown, plain text, HTML, CSV, JSON, YAML, XML, SVG, Office Open XML, and common source-code text files. Search uses local keyword matching over AI-generated metadata and extracted text. Optional vector search is available with a separate OpenAI-compatible embedding model. The desktop AI supports PDF text extraction for attachments, with Windows OCR for scanned pages when the required recognition language is installed.

When folder analysis is enabled, extracted text is sent to the endpoint configured by the user for category, summary, and keyword generation. Retrieved passages are sent to that same endpoint when they are relevant to a chat question. Source files stay in their original folders.

## Apply the Patch

Check out the AFFiNE v0.27.4 source tree beside this repository, with this repository in a folder named `knowme`. Run the following from the root of the AFFiNE source tree.

```powershell
git apply --binary ../knowme/patches/affine-v0.27.4-knowme.patch
git apply --binary ../knowme/patches/knowme-github-releases.patch
Copy-Item ../knowme/assets/knowme-app-* packages/frontend/apps/electron/resources/icons/
Copy-Item ../knowme/assets/knowme-thinking.png packages/frontend/core/src/blocksuite/ai/components/ai-message-content/
```

Use Node.js 22 and Yarn 4.18.0 to build the Windows desktop renderer and Electron main process.

```powershell
$env:AFFINE_PERSONAL_BUILD = '1'
$env:BUILD_TYPE = 'stable'
yarn affine bundle -p @affine/electron-renderer
yarn affine build -p @affine/electron
yarn workspace @affine/electron package
yarn workspace @affine/electron make-nsis
```

The Windows installer is generated as `KNOWME Setup <version>.exe`. Set `--user-data-dir` to a user-owned profile directory when launching the app.

## GitHub Releases

The packaged updater checks GitHub Releases for `ningchangjiu-code/KNOWME`. Push a stable version tag such as `v0.27.2` to build and publish a Windows x64 NSIS installer. The release workflow attaches the installer and `latest.yml`, which the app uses to verify and download updates. Release assets use a versioned `knowme-<version>-stable-windows-x64.nsis.exe` filename.

KNOWME 0.27.0 installations have automatic updating disabled. Install the first Releases-enabled version manually. Later stable releases can update through the app.

## API Setup

In the AI dock, enter an API base URL and key, then choose **检测接口并加载模型**. KNOWME probes the endpoint's model catalog and selects the matching protocol. The key is encrypted by Electron `safeStorage` and is not included in renderer state or this repository.

Providers that expose an OpenAI-compatible `/models` endpoint are supported through the OpenAI-compatible protocol. Anthropic and Gemini use their native model-list and streaming endpoints.

## Source and Licensing

This is a source patch repository, not a forked copy of all AFFiNE source files. Apply it to the matching AFFiNE source version. AFFiNE contains components under different licenses. The upstream repository's notices and license terms continue to apply to every upstream file, including any source tree used to build KNOWME. This patch does not grant rights to redistribute AFFiNE Enterprise Edition files.

Upstream source: [toeverything/AFFiNE](https://github.com/toeverything/AFFiNE)

## Android Collector

The Android collector prototype lives in `packages/frontend/apps/knowme-collector`. Build it with `build.ps1` after installing the Android SDK and JDK. It keeps captured items in an offline inbox and accepts Android share intents. Windows pairing and authenticated LAN transfer remain a separate phase.

## Test Reports

The 2026-11-29 KNOWME real-world baseline, full evidence, regression results, and extension cases are archived in [`test-results/2026-11-29`](test-results/2026-11-29/README.md). Read the [HTML report](test-results/2026-11-29/KNOWME-%E5%AE%9E%E6%B5%8B%E6%8A%A5%E5%91%8A.html) or the [evidence workbook](test-results/2026-11-29/KNOWME-%E5%AE%9E%E6%B5%8B%E8%AF%81%E6%8D%AE.xlsx).
