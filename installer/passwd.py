"""SHA-512 crypt (the format of /etc/shadow) without the removed crypt module."""
import hashlib
import secrets

ALPHABET = "./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
ORDER = [(0, 21, 42), (22, 43, 1), (44, 2, 23), (3, 24, 45), (25, 46, 4), (47, 5, 26), (6, 27, 48), (28, 49, 7),
         (50, 8, 29), (9, 30, 51), (31, 52, 10), (53, 11, 32), (12, 33, 54), (34, 55, 13), (56, 14, 35), (15, 36, 57),
         (37, 58, 16), (59, 17, 38), (18, 39, 60), (40, 61, 19), (62, 20, 41)]


def sha512_crypt(password, salt=None, rounds=100000):
    pw = password.encode()
    salt = salt or "".join(secrets.choice(ALPHABET) for _ in range(16))
    s = salt.encode()
    H = hashlib.sha512
    b = H(pw + s + pw).digest()

    def stretch(d, n):
        return d * (n // 64) + d[:n % 64]
    a = H(pw + s + stretch(b, len(pw)))
    n = len(pw)
    while n:
        a.update(b if n & 1 else pw)
        n >>= 1
    a = a.digest()
    p = stretch(H(pw * len(pw)).digest(), len(pw))
    t = stretch(H(s * (16 + a[0])).digest(), len(s))
    for i in range(rounds):
        h = H(p if i & 1 else a)
        if i % 3:
            h.update(t)
        if i % 7:
            h.update(p)
        h.update(a if i & 1 else p)
        a = h.digest()

    def b64(v, n):
        out = ""
        for _ in range(n):
            out += ALPHABET[v & 63]
            v >>= 6
        return out
    text = "".join(b64(a[x] << 16 | a[y] << 8 | a[z], 4) for x, y, z in ORDER) + b64(a[63], 2)
    return f"$6${'' if rounds == 5000 else f'rounds={rounds}$'}{salt}${text}"
