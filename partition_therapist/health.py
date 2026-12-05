"""Disk health: SMART (SATA/SAS) and NVMe health logs (smartctl -j)."""
from __future__ import annotations

from .common import have, is_root, run_json
from .i18n import _
from .status import block_devices

# ATA attributes whose raw value going up means the disk is starting to die
# virtio and xen disks: a vm's disk has no smart of its own
VIRTUAL_PREFIXES = ("vd", "xvd")

CRITICAL_ATTRS = {
    5: "Reallocated_Sector_Ct",
    187: "Reported_Uncorrect",
    197: "Current_Pending_Sector",
    198: "Offline_Uncorrectable",
}


def physical_disks() -> list[dict]:
    return [d for d in block_devices() if d.get("type") == "disk" and not d["name"].startswith(("zram", "ram", "fd"))]


def check(disk: dict) -> dict:
    res = {
        "device": disk["path"],
        "model": (disk.get("model") or "").strip(),
        "size": disk.get("size"),
        "status": "unknown",   # ok | warn | fail | unknown | virtual
        "temp_c": None,
        "power_on_hours": None,
        "issues": [],
        "details": {},
    }
    if (disk.get("name") or "").startswith(VIRTUAL_PREFIXES):
        res["status"] = "virtual"
        return res
    if not have("smartctl"):
        res["issues"].append(_("no_smartctl"))
        return res
    if not is_root():
        res["issues"].append(_("smart_root"))
        return res

    data = run_json(["smartctl", "-j", "-a", disk["path"]]) or {}
    rc = (data.get("smartctl") or {}).get("exit_status", 0)
    if rc & 0b11:  # bit0: command line, bit1: device open failed
        msgs = [m.get("string", "") for m in (data.get("smartctl") or {}).get("messages", [])]
        res["issues"].append(_("smart_unreadable", why="; ".join(msgs) or f"exit {rc}"))
        return res

    res["model"] = data.get("model_name") or res["model"]
    res["temp_c"] = (data.get("temperature") or {}).get("current")
    res["power_on_hours"] = (data.get("power_on_time") or {}).get("hours")
    passed = (data.get("smart_status") or {}).get("passed")
    status = "ok" if passed else ("fail" if passed is False else "unknown")
    if passed is False:
        res["issues"].append(_("smart_failed"))

    for a in (data.get("ata_smart_attributes") or {}).get("table", []):
        if a.get("id") in CRITICAL_ATTRS:
            raw = (a.get("raw") or {}).get("value", 0)
            res["details"][CRITICAL_ATTRS[a["id"]]] = raw
            if raw:
                res["issues"].append(f"{CRITICAL_ATTRS[a['id']]} = {raw}")
                status = "fail" if status == "fail" else "warn"

    nv = data.get("nvme_smart_health_information_log")
    if nv:
        res["details"].update({
            "percentage_used": nv.get("percentage_used"),
            "media_errors": nv.get("media_errors"),
            "critical_warning": nv.get("critical_warning"),
            "available_spare": nv.get("available_spare"),
            "available_spare_threshold": nv.get("available_spare_threshold"),
            # one nvme data unit is 1000 * 512 bytes
            "written": nv["data_units_written"] * 512_000 if nv.get("data_units_written") is not None else None,
        })
        if nv.get("critical_warning"):
            res["issues"].append(_("nvme_critical", v=nv["critical_warning"]))
            status = "fail"
        if nv.get("media_errors"):
            res["issues"].append(_("nvme_media", v=nv["media_errors"]))
            status = "fail" if status == "fail" else "warn"
        spare, floor = nv.get("available_spare"), nv.get("available_spare_threshold")
        if spare is not None and floor and spare <= floor and not nv.get("critical_warning"):
            res["issues"].append(_("nvme_spare", v=spare, t=floor))
            status = "fail"
        used = nv.get("percentage_used") or 0
        if used >= 100:
            res["issues"].append(_("wear_over", p=used))
            status = "fail" if status == "fail" else "warn"
        elif used >= 80:
            res["issues"].append(_("wear_high", p=used))
            status = "fail" if status == "fail" else "warn"

    if res["temp_c"] and res["temp_c"] >= 60 and status == "ok":
        res["issues"].append(_("temp_high", t=res["temp_c"]))
        status = "warn"
    res["status"] = status
    return res


def check_all() -> list[dict]:
    return [check(d) for d in physical_disks()]
