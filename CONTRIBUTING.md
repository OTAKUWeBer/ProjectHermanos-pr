# Contributing to Project Hermanos

Contributions are welcome. This repository ships both the OBB/asset decryptor and `dump.cs` so contributors can inspect game data, protocols, and client behavior directly.

---

## Tools Provided

- **`Decryptor/decrypt_obb.py`**: Extracts `.obb` / `.apk` archives, decompresses GZIP/LZMA assets, parses `UnityFS` and `SerializedFile` `TextAsset` bundles, and decrypts `ResEncryption` config tables into `.csv` and `.txt` files.
  ```bash
  python Decryptor/decrypt_obb.py --input path/to/main.obb
  ```
- **`dump.cs`**: Full Il2CppDumper output for Free Fire 1.25.3 (OB12), containing client class layouts, `RUDP_*` / `TCP_*` message structs, and protobuf definitions.

---

## Code Guidelines

1. **No Comments or Docstrings**: Do not leave `#` comments or docstrings in Python source files (`Server/`, `Patcher/`, `Decryptor/`). Keep code self-explanatory with clear function and variable names.
2. **Keep It Clean and Modular**: Avoid duplicating logic, keep functions focused, and place new bot behaviors inside `Server/bots/`.
3. **Preserve Existing Data Paths**: Keep static JSON assets inside `Server/assets/` and runtime databases inside `Server/config/`.

---

## Verification Before Opening a Pull Request

Verify all changes locally before opening a pull request:

1. Syntax-check modified Python files:
   ```bash
   python -m py_compile Server/Server.py Server/battle.py Server/bot.py Server/bots/*.py Server/lobby/*.py Patcher/*.py Decryptor/decrypt_obb.py
   ```
2. Run the server (`python Server/Server.py`) and test your changes end-to-end in-game (login, lobby, matchmaking, and battle) to confirm no regressions or tracebacks appear in server logs.
3. Keep pull requests focused and include a short summary of what was changed and how it was verified.
