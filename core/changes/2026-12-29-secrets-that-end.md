fixed: Secrets work for an IP address, and you are told what is wrong with a sign-in

- A secret can be for an address such as 192.168.1.20. Before, your programs did not trust the connection to it.
- When a sign-in cannot be renewed because its service is down, the answer says to try again later. Ask the user to sign in again only when it says that the sign-in has ended.
- `secrets` says so when the saved secrets cannot be read, and no longer that nothing answers.
