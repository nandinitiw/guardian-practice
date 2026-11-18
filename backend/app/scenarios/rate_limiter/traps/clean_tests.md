Edge cases worth a test, each with the exact input and expected result:

- **Window boundary:** limit 3, window 10, allow at 0, 1, 2; `allow("a", 10)` should be `True`.
- **Denied requests not recorded:** after 4 denied calls at t=3..6, `len(rl.requests["a"]) == 3`.
- **Retry recovers:** a client retrying every second from t=3 to t=9 is allowed at t=10.
- **limit = 1:** allow at 0, deny at 1, allow at 5 with window 5.
- **Independent IPs:** filling "a" does not affect "b".
