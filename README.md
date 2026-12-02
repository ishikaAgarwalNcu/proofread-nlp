# Proofread

Open this folder in VS Code, then run `python3 app.py` in the integrated terminal. On Windows use `py app.py`. Open http://127.0.0.1:8765 in your browser.

- **New doc** opens a blank draft.
- **Upload doc** imports UTF-8 text or text from a Word `.docx` file. Formatting is flattened into plain text. Files can be up to 5 MB and imported drafts up to 20,000 characters.
- Edit on the left and review spelling, grammar, punctuation, and capitalization on the right. Click the suggestion heading to select its text, then apply or dismiss the edit. Undo is available after applying a suggestion and resets when you type directly.

The draft is held in the browser tab. Copy any edits you want to keep before replacing the draft or closing the tab. Proofread does not edit the uploaded file.

Proofread automatically connects to LanguageTool at `http://127.0.0.1:8081/v2/check`. When launched from VS Code, Proofread reuses a running local checker or starts an installed LanguageTool server for the session. The Suggestions panel shows when LanguageTool is active. The app uses built-in checks if the server is unavailable. Set `LANGUAGETOOL_URL` to override the endpoint or set it to an empty string to use built-in checks only.

On another Mac, install the checker with `brew install languagetool` and start it with `brew services start languagetool`. See the [LanguageTool server guide](https://dev.languagetool.org/http-server) for other setups. Run Proofread as usual with `python3 app.py`.
