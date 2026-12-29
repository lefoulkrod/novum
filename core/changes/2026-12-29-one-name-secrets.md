changed: What puts the real secrets in place of the fake ones is called secrets too

- It was `proxy` in your network, and is `secrets`. Your programs know it by themselves, from `HTTPS_PROXY`. Search what you made for `proxy:8080` and write `secrets:8080` there, such as in a program that asks http://secrets:8080/secrets or in settings of your own.
- Its certificate is `/secrets/certificate.pem`, and no longer `/proxy/proxy.pem`.
- If programs do not trust it, the problem has the id `secrets`.
- All that the user saved still works, and the fake tokens are the same.
