from pathlib import Path
import shutil


def patch_main(root: Path) -> None:
    p = root / "main.py"
    if not p.exists():
        print("main.py tidak ada")
        return
    src = p.read_text(encoding="utf-8")
    if "ExternalIntelHub" in src:
        print("main.py: sudah ada ExternalIntelHub")
        return

    shutil.copy(p, str(p) + ".bak")
    lines = src.splitlines()

    # 1. Taruh import di dekat bagian atas setelah import modul utama
    imp_block = [
        "try:",
        "    from external_intel_hub import ExternalIntelHub",
        "except Exception:",
        "    ExternalIntelHub = None",
    ]
    insert_imp = 0
    for idx, line in enumerate(lines):
        if line.startswith(("from ", "import ")):
            insert_imp = idx + 1
        elif idx > 15 and line.strip() and not line.startswith(("from ", "import ", "try:", "    ", "except")):
            break
    lines[insert_imp:insert_imp] = imp_block

    # 2. Tambah whitehouse_headlines di dekat latest_scanner_summary
    for idx, line in enumerate(lines):
        if "latest_scanner_summary" in line:
            ind = line[: len(line) - len(line.lstrip())]
            lines.insert(
                idx,
                f'{ind}"whitehouse_headlines": ExternalIntelHub().fetch_whitehouse_headlines(limit=3) if ExternalIntelHub else [],',
            )
            break

    # 3. Tambah status ExternalIntelHub setelah baris MetaApi di /status_api
    for idx, line in enumerate(lines):
        if "MetaApi" in line and ".append(" in line:
            list_var = line.strip().split(".append(")[0]
            ind = line[: len(line) - len(line.lstrip())]
            end_idx = idx
            while end_idx < len(lines) and not lines[end_idx].strip().endswith(")"):
                end_idx += 1
            hook = [
                f"{ind}if ExternalIntelHub is not None:",
                f"{ind}    try:",
                f"{ind}        for _k, (_ok, _msg, _ms) in ExternalIntelHub().check_all_external_status().items():",
                f'{ind}            {list_var}.append(f"{{\'✅ AKTIF\' if _ok else \'⚠️ TERBATAS/KOSONG\'}} {{_k}} ({{_ms}}ms)\\n   └ {{_msg}}")',
                f"{ind}    except Exception as _e:",
                f'{ind}        {list_var}.append(f"⚠️ TERBATAS/KOSONG External Intel Hub (0ms)\\n   └ {{str(_e)[:80]}}")',
            ]
            lines[end_idx + 1 : end_idx + 1] = hook
            break

    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("main.py: berhasil di-patch")


def patch_execution_engine(root: Path) -> None:
    p = root / "execution_engine.py"
    if not p.exists():
        print("execution_engine.py tidak ada")
        return
    src = p.read_text(encoding="utf-8")
    if "DARURAT: Posisi" in src:
        print("execution_engine.py: sudah ada emergency SL guard")
        return

    lines = src.splitlines()
    for idx, line in enumerate(lines):
        if "sl_res = self._binance_request" in line:
            ind = line[: len(line) - len(line.lstrip())]
            end_idx = idx
            while end_idx < len(lines) and (
                lines[end_idx].strip() == ""
                or len(lines[end_idx]) - len(lines[end_idx].lstrip()) > len(ind)
                or lines[end_idx].lstrip().startswith((")", "}", "]"))
            ):
                end_idx += 1
            block = [
                f'{ind}if not sl_res.get("ok"):',
                f'{ind}    self._binance_request("POST", "/fapi/v1/order", {{"symbol": clean_sym, "side": opp_side, "type": "MARKET", "quantity": net_qty, "reduceOnly": "true"}})',
                f'{ind}    return {{"mode": mode_label, "horizon": horizon_label, "plan": plan, "message": f"DARURAT: Posisi {{side}} ditutup karena Hard SL gagal."}}',
            ]
            shutil.copy(p, str(p) + ".bak")
            lines[end_idx:end_idx] = block
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            print("execution_engine.py: berhasil di-patch")
            return
    print("execution_engine.py: baris sl_res tidak ketemu")


def patch_critical_thinking(root: Path) -> None:
    p = root / "critical_thinking_engine.py"
    if not p.exists():
        print("critical_thinking_engine.py tidak ada")
        return
    src = p.read_text(encoding="utf-8")
    new_src = src.replace("quant_cloud_audit.db", "quant_agentlang_247.db").replace("14 <= hr < 18", "13 <= hr < 18")
    if new_src != src:
        shutil.copy(p, str(p) + ".bak")
        p.write_text(new_src, encoding="utf-8")
        print("critical_thinking_engine.py: berhasil di-patch")
    else:
        print("critical_thinking_engine.py: sudah sinkron")


if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    patch_main(base)
    patch_execution_engine(base)
    patch_critical_thinking(base)
