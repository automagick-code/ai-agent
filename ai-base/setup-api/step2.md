# Step 2: back end
Read: web/api.py (chat), web/api_chat.py.
1. In web/api_chat.py move the wrapper start into a function `ensure_wrapper(app)` that returns its port;
   llamachat() uses it.
2. Add GET /api/requests -> {"url": "http://127.0.0.1:<port>", "items": reqlog.log.items()} (call ensure_wrapper
   first, so the address works as soon as the page is opened).
3. web/api.py chat(): so our own chat is listed too, try `port = api_chat.ensure_wrapper(app)` and pass that
   port to stream_chat; if it raises ApiError use st["port"] as before.
4. In ensure_wrapper call webwrap.start(..., port=webwrap.PORT), so a test can set webwrap.PORT = 0.
   Test in tests/test_chat_api.py that /api/requests returns a list.
5. When the model is not ready the wrapper already answers 503. Leave that.
