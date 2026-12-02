# Proofread

Proofread is a local English proofreading assistant built for an NLP project by Ishika Agarwal and Siya Yadav. It highlights likely spelling, grammar, punctuation, and capitalization issues, explains each suggestion, and lets the writer choose which edits to apply.

## Features

- Start a new draft, paste text, or import a UTF-8 `.txt` or Word `.docx` file.
- Review inline highlights and filter suggestions by category.
- Apply or dismiss individual suggestions and undo applied edits.
- Scroll the suggestion list independently from the draft.

## Run locally

You need Python 3 and a web browser. The Python backend uses the standard library, so there are no Python packages to install.

1. On GitHub, select **Code → Download ZIP** and extract the archive.
2. Open the extracted folder in VS Code. In its terminal, run:

   ```sh
   python3 app.py
   ```

   On Windows, use `py app.py`.

3. Leave the terminal running and open [Proofread](http://127.0.0.1:8765) in your browser.

### Enable broader checking with LanguageTool

Proofread looks for a local LanguageTool server at `http://127.0.0.1:8081/v2/check`. It can reuse a running server or start an installed `languagetool-server` for the session. If the server is unavailable, the built-in rules still work.

On macOS with Homebrew, install LanguageTool with:

```sh
brew install languagetool
```

Restart Proofread and check a draft. The Suggestions panel shows **LanguageTool active** when the connection is working. If needed, start the service with `brew services start languagetool`. For other platforms, see the [LanguageTool server setup guide](https://dev.languagetool.org/http-server).

## Try it

Paste this text into a new draft:

```text
hi how are you doing? I have saw that film twice.
The printer stopped working we had to use the one upstairs.
```

Look for **Hi,**, **seen**, and a semicolon before **we**. Apply a suggestion, then use **Undo suggestion** to reverse it.

## How NLP is used

The browser sends the draft to Python over HTTP after a short typing pause. Python uses built-in rules to match known error patterns and, when available, sends the draft to the local LanguageTool server for broader analysis. For example, *saw* is valid in “I saw the film,” but the pattern *have saw* calls for *have seen*.

Python combines the results and returns the text range, category, explanation, and replacement for each suggestion. When both checkers flag the same range, the built-in correction takes priority. JavaScript uses those ranges to display suggestions and apply the chosen edits.

## Project files

| File | Purpose |
| --- | --- |
| `app.py` | Local Python server, proofreading rules, LanguageTool integration, and file import |
| `app.js` | Draft checking requests, inline highlights, and suggestion controls |
| `index.html` | Editor and suggestions panel markup |
| `style.css` | Page styling and independent panel scrolling |
| `README.md` | Project overview, setup, and demo instructions |

## Evaluation and limitations

In one development smoke test on the same mixed-error draft, the built-in rules returned **7 suggestions** and the combined checker returned **13**. These are raw suggestion counts. A benchmark with labeled errors and clean sentences would be needed to measure precision, recall, and first-suggestion accuracy.

The interface checks US English. Word uploads extract plain text and flatten formatting. Drafts are held in the browser tab, so copy your edits before refreshing or replacing a draft. Proofread may miss complex errors or suggest a different valid edit from another checker.

## References

- [LanguageTool Development Overview](https://dev.languagetool.org/development-overview.html)
- [LanguageTool Embedded HTTP Server](https://dev.languagetool.org/http-server)
