# Step 1: record requests
First check core/webwrap.py exists. If not, write BLOCKED "do setup-tools first" and stop.
Copy setup-api/given/reqlog.py -> core/reqlog.py and given/test_reqlog.py -> tests/test_reqlog.py.
Then make these edits in core/webwrap.py:
1. Import: `from . import reqlog`
2. In _forward, after `body = ...` is read: `item = reqlog.log.begin(self.command, self.path, body)`
3. Replace the try/except/finally block at the end of _forward with:
```python
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3600)
        status, cancelled = None, False
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            response = conn.getresponse()
            status = response.status
            self._relay(response, values, item)
        except (OSError, http.client.HTTPException):
            cancelled = status == 200                     # model stopped or the page went away
        finally:
            conn.close()
            reqlog.log.end(item, status, cancelled)
```
4. Change `def _relay(self, response, values)` to also take `item`. In its last loop, first line inside:
   `reqlog.log.feed(item, chunk)`
If the file already differs from this, keep its behaviour and add only the three log calls (begin, feed, end).
