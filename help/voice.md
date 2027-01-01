<!--
page: Voice
opens: Voice
files: static/js/voice.js, static/js/voices.js, static/js/talk.js, core/said_orders.py, core/said_help.py, core/dictate.py, core/caret.py, core/voice_joins.py, core/tidy.py, core/manner.py
-->
# Voice

Talk to your model, hear its answers, or dictate into any program. All of it runs on this PC, and no sound is kept.

## Two ways to talk
- **Microphone button:** click, speak, click. The text stands in the message box.
- **Headphones button:** it listens all the time. Say "send it" to send. "Go to sleep" ends it, and the wake words ("hey agent") bring it back.

## Dictate into another program
Say "dictate anywhere", or choose "Where my cursor is" at "Your words go". Then click into a text box of any program and talk.

- **In the middle of a text:** it looks at what stands beside the cursor and adds the blanks. It writes a capital only where a sentence begins.
- **Mark some words and talk:** your words take their place.
- It never presses Enter by itself. "Send it" and "press enter" do.
- Did you change the window while you spoke? Then nothing is typed, and the text is in your clipboard.

## What you can say
Say it alone, with a short pause before and after. In the middle of a sentence these are ordinary words.

| Say | What happens |
|---|---|
| "press space", "press delete", "press backspace three times" | Presses that key. Tab, escape, home, end and the arrows work too |
| "space", "delete", "backspace" | The same, when you say nothing else right after a click |
| "delete that" | What you marked goes. Without a mark: the last piece you said |
| "delete the last two words", "delete the next word" | The words beside the cursor go |
| "select the last three words", "go to the end of the line" | Marks words, moves the cursor |
| "change X to Y" | Changes a word you have just said |
| "undo" | Takes the last change back |

"Voice commands help" shows all of them.

## How the text gets into a program
It is typed: Symphony sends each line as letters, all in one go, and your clipboard is not touched. Some windows take no letters, such as another PC through Moonlight. For those go to Computer use, Programs and set **Dictated words** to Pasted. A program or a website can have its own answer: click its name.

## Models
- **Listening:** the models that turn your voice into text. Does it hear you wrong: take a larger one. Too slow: a smaller one. "Second pass" lets a bigger one listen to the whole sentence once more after a pause. "Own model file" takes a file of your own.
- **Voices for reading aloud:** get more voices, and listen to them.

## Clean-up
Light takes out "um", words said twice and broken-off starts. By the model makes the text readable before it is sent, and the program checks that no number, name or "not" was lost. "As I said it" brings your own words back.

## Other voices
It stays with the voice that started, so the television and other people are left out. You can also teach it your voice and choose "Only my voice". "How strict" helps when it leaves you out, or lets others in.

## When something is odd
- **No blank beside the new words:** that program does not tell what stands beside the cursor. Say "press space".
- **It writes a name wrong:** say "learn the word ...", or write it into "Names it should know".
- **Words it was not sure of** have a thin line below them. Click one for other choices.
