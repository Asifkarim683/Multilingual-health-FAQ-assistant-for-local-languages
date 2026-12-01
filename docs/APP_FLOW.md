# App Flow and User Journeys (v2)

Related: PRD.md, design.md, openapi.yaml

## 1. Screen inventory

The app is a single page. There are no routes besides `/`. The optional query parameter `?lang=hi` preselects a language.

| ID | Screen or surface | Purpose |
|---|---|---|
| S1 | Home (empty chat) | Greeting, example questions, quick topics |
| S2 | Chat thread | User messages and assistant cards |
| S3 | Answer card | Normal answer with citations, listen, feedback |
| S4 | Emergency card | Fixed emergency response |
| S5 | Refusal card | Dosage or diagnosis refusal |
| S6 | Out-of-scope card | Question not covered by sources |
| S7 | Error card | Network, rate limit, or server error |
| S8 | About modal | Purpose, limits, privacy, data sources |
| S9 | Sources modal | List of knowledge base documents |

Persistent elements: header (title, language switcher, About button) and composer (input, mic, send, clear).

## 2. Navigation map

```mermaid
flowchart TD
    S1["S1 Home"] -->|"type, tap example, tap topic"| S2["S2 Chat thread"]
    S2 --> S3["S3 Answer"]
    S2 --> S4["S4 Emergency"]
    S2 --> S5["S5 Refusal"]
    S2 --> S6["S6 Out of scope"]
    S2 --> S7["S7 Error"]
    S1 --> S8["S8 About"]
    S2 --> S8
    S3 --> S9["S9 Sources"]
    S8 --> S9
    S7 -->|"Retry"| S2
```

## 3. Primary journey: ask a question

1. User opens the app. Language is read from localStorage, else `?lang`, else browser language if supported, else English.
2. S1 shows a greeting, 4 example questions, and 5 quick topic chips in the active language.
3. User types, speaks, or taps an example or chip.
4. The message appears in the thread immediately. The composer is disabled and a loading card appears.
5. Response arrives and renders as S3, S4, S5, or S6 depending on `status`.
6. The thread scrolls to the start of the new card. Composer re-enables and keeps focus (except on touch devices where the keyboard is dismissed).

## 4. Surface-by-surface behaviour

### 4.1 Header
| Control | Behaviour |
|---|---|
| Language switcher | Dropdown of 6 languages with native names. Choosing one updates UI strings, example questions, font, and the voice recognition language. Does not clear the thread. Experimental languages show an "experimental" tag. |
| About button | Opens S8. Focus moves into the modal; Escape or Close returns focus to the button. |

### 4.2 Composer
| Control | Behaviour |
|---|---|
| Text input | Multiline, grows up to 4 lines. Enter sends, Shift+Enter inserts a newline. Limit 1000 characters with a counter shown after 900. |
| Send | Disabled when input is under 2 non-space characters or while a request is in flight. |
| Clear (X) | Visible when input is not empty. Clears input and refocuses it. |
| Mic | Starts speech recognition in the active language. While listening: button shows active state, interim text fills the input. Tap again to stop. |
| Quick topic chips | Tapping fills and sends a predefined question for that topic. |

### 4.3 Answer card (S3)
Contents in order: optional "Interpreted as" notice, summary, sections with bullets, citation badges, source list, disclaimer, action row.

| Control | Behaviour |
|---|---|
| Citation badge `[n]` | Scrolls to and highlights the matching source row. |
| Source row link | Opens the original document in a new tab (`rel="noopener noreferrer"`). |
| Listen | Requests audio for this answer. See audio states below. |
| Thumbs up or down | Sends feedback once. After a thumbs down, show a reason list (Wrong, Unclear, Unsafe, Wrong language, Other). Selecting a reason or dismissing finishes. Buttons then show a thanks state and are disabled. |
| "Read in" language pills | Re-asks the same question in another language. Uses a client cache for example questions. |
| Simplified answer notice | Shown when `generation_mode` is `extractive`: "This is a simplified answer from our sources." |

### 4.4 Emergency card (S4)
Red styled card, role="alert". Shows the emergency message, large tap-to-call buttons for 112 and 108 (`tel:` links), and a short line to go to the nearest hospital. No citations, no feedback buttons, no Listen. It stays visible at the top of the thread view until the user dismisses it.

### 4.5 Refusal card (S5)
Amber card. Explains that the assistant cannot give dosages, prescriptions, or diagnoses and recommends a doctor or pharmacist. Offers up to 2 related safe example questions.

### 4.6 Out-of-scope card (S6)
Neutral card. Says the question is not covered by the sources, suggests rephrasing, and shows the topic chips.

### 4.7 About modal (S8)
Text: what the assistant is, what it will not do, that answers come only from listed public health sources, that question text is sent to a third-party AI provider to produce answers, that no personal data or raw questions are stored, and how to report a problem. Link to Sources (S9).

### 4.8 Sources modal (S9)
Table or list of documents: title, authority, language, retrieval date, link. Filter by language.

## 5. Edge states

### 5.1 Empty
| Place | State |
|---|---|
| Thread | S1 greeting and examples |
| Input | Placeholder in active language; Send disabled |
| Sources modal | If the list fails to load, show an error with Retry |

### 5.2 Loading
| Place | State |
|---|---|
| Ask request | Skeleton assistant card with text "Searching verified guidance..." in active language. After 8 s add "Still working..." |
| Languages config at startup | Full-page spinner up to 3 s, then fall back to built-in English strings |
| Audio request | Listen button shows spinner and is disabled |

### 5.3 Error
| Condition | Behaviour |
|---|---|
| Network offline or timeout | S7: "Could not reach the server" with Retry (resends last question) |
| HTTP 429 | S7: "Too many requests, try again in a moment" with a disabled Retry for the `Retry-After` seconds |
| HTTP 422 | Inline composer error (length or empty); no card |
| HTTP 5xx | S7: generic error with request id shown in small text, Retry |
| LLM down on server | Not an error for the user: extractive answer with the simplified notice |

### 5.4 Voice and audio
| Condition | Behaviour |
|---|---|
| Speech recognition unsupported | Mic button not rendered |
| Permission denied | Inline message under composer: "Microphone access is blocked"; text input continues to work |
| No speech detected | Stops after timeout; input unchanged; brief hint |
| Recognition language unavailable | Mic shown with a tooltip; on failure show a hint to type |
| Audio unavailable for the language (for example Odia in v1) | Listen button not rendered |
| Audio request fails | Try browser speech synthesis if a voice exists for the language, otherwise show "Audio unavailable" |
| Playback | Play, pause, stop; speed cycles 0.85x, 1x, 1.25x; only one answer plays at a time |

### 5.5 Language
| Condition | Behaviour |
|---|---|
| User writes in a different script than the selected language | Backend answers in the language of the selected UI language unless `language` is `auto`; UI offers a one-tap "Answer in {detected language}" |
| Experimental language | Banner on each answer: "This language is experimental. Please verify with a health worker." |

### 5.6 Input edge cases
| Input | Behaviour |
|---|---|
| Under 2 or over 1000 characters | Blocked client-side; server returns 422 as a backstop |
| Only emoji or symbols | Server treats as out of scope |
| HTML or script text | Displayed as plain text; never executed |
| Repeated identical question | Served from cache; same card |

## 6. Accessibility behaviour
- All controls reachable by keyboard in visual order; visible focus ring.
- New assistant cards are announced with `aria-live="polite"`; emergency cards use `role="alert"`.
- Icon-only buttons have `aria-label` in the active language.
- Touch targets at least 44 by 44 px.
- Respect `prefers-reduced-motion`.

## 7. Responsive behaviour
| Width | Layout |
|---|---|
| Under 640 px | Single column, composer fixed at bottom with safe-area inset, chips scroll horizontally |
| 640 to 1024 px | Centered column, max width 720 px |
| Over 1024 px | Centered column, max width 760 px, modals centered |
The thread has bottom padding equal to the composer height so content is never hidden behind it. When the on-screen keyboard opens the composer stays above it.
