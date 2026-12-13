# Task G: save chats in a file on this PC
Read only: static\js\chat.js (top, init, send), web\api_chat.py, static\js\history.js.
Problem: chats are kept in the browser and get lost.
Change:
1. New file core\chatstore.py: load(base) and save(base, chats) using base/"config"/"chats.json", utf-8.
   Missing or broken file gives []. Keep at most 30 chats.
2. web\api_chat.py: add to ROUTES GET /api/chats -> {"chats": [...]} and POST /api/chats {"chats": [...]}.
3. chat.js: start with chats = []. In init, load from GET /api/chats, then set activeId and draw.
   If the server list is empty, use the old localStorage list once.
   saveChats() posts the list. The server refuses over 2 MB: while the JSON is over 1,500,000
   characters, drop the oldest chat from what is sent.
4. chat.js send(): also call saveChats() right after the user message is added.
5. chat.js: change the "reply length limit" message to "Stopped: the context is full. Type continue."
6. Check history.js: the loop must be i < messages.length (NOT length - 1).
7. New test tests\test_chatstore.py for load/save.
User checks: ask "my word is banana", then "what is my word?": it says banana. Close the app, wait
10 seconds, reopen: the chat is listed and opens. File ai-base\config\chats.json exists.
