"""Message catalog. Every user-facing string lives here, in English and Turkish.

Language: --lang, else PT_LANG, else LC_ALL / LC_MESSAGES / LANG (tr* -> Turkish), else English.
Command names, target ids and JSON keys are never translated, so scripts don't care.
"""
from __future__ import annotations

import os

LANGS = ("en", "tr")
_lang = "en"


def detect(env=None) -> str:
    env = os.environ if env is None else env
    for var in ("PT_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        v = env.get(var)
        if v:
            return "tr" if v.lower().startswith("tr") else "en"
    return "en"


def set_lang(lang: str | None = None) -> str:
    global _lang
    _lang = lang if lang in LANGS else detect()
    return _lang


def lang() -> str:
    return _lang


def num(n: int) -> str:
    """1234567 -> '1,234,567' in english, '1.234.567' in turkish."""
    s = f"{n:,}"
    return s.replace(",", ".") if _lang == "tr" else s


def _(key: str, **kw) -> str:
    en, tr = MSG[key]
    s = tr if _lang == "tr" else en
    return s.format(**kw) if kw else s


MSG: dict[str, tuple[str, str]] = {
    # ---- general
    "app_desc": ("disk management for ubuntu 22.04 servers. it listens. it cleans. it never judges.",
                 "ubuntu 22.04 sunucuları için disk yönetimi. dinler, temizler, yargılamaz."),
    "needs_root": ("{what} needs root: sudo {cmd}", "{what} root yetkisi gerektirir: sudo {cmd}"),
    "not_a_dir": ("not a directory: {path}", "dizin değil: {path}"),
    "cmd_not_found": ("command not found: {cmd}", "komut bulunamadı: {cmd}"),
    "step_failed": ("!! step failed (exit {rc}), skipping the rest.",
                    "!! adım başarısız (çıkış kodu {rc}), kalan adımlar atlandı."),
    "demo_ran": ("(demo) nothing was actually run.", "(demo) gerçekte hiçbir şey çalıştırılmadı."),
    "cancelled": ("cancelled.", "iptal edildi."),
    "yes_answers": ("y,yes", "e,evet,y,yes"),
    "yn": ("[y/N]", "[e/H]"),

    # ---- argparse help
    "h_lang": ("interface language", "arayüz dili"),
    "h_demo": ("use a made-up server instead of this machine (safe, nothing runs)",
               "bu makine yerine uydurma bir sunucu kullan (güvenli, hiçbir şey çalışmaz)"),
    "h_json": ("machine-readable output", "makinenin okuyacağı çıktı"),
    "h_status": ("disks, fullness, inodes and warnings", "diskler, doluluk, inode ve uyarılar"),
    "h_usage": ("what is taking up the space, per directory", "dizin bazında alanı ne kaplıyor"),
    "h_top": ("how many entries to show", "gösterilecek girdi sayısı"),
    "h_allfs": ("cross into other filesystems too", "başka dosya sistemlerine de geç"),
    "h_health": ("smart / nvme disk health", "smart / nvme disk sağlığı"),
    "h_clean": ("cleanup (default: preview only)", "temizlik (varsayılan: yalnızca önizleme)"),
    "h_targets": ("only these targets (e.g. apt-cache journal)", "yalnızca bu hedefler (ör. apt-cache journal)"),
    "h_apply_clean": ("actually clean", "temizliği uygula"),
    "h_yes": ("don't ask per target", "hedef başına onay sorma"),
    "h_verbose": ("show the commands that would run", "çalışacak komutları göster"),
    "h_grow": ("find unused disk / lvm space and grow into it", "kullanılmayan disk/LVM alanını bul ve büyüt"),
    "h_apply_grow": ("apply proposal number N", "N numaralı öneriyi uygula"),
    "h_tui": ("interactive terminal interface", "etkileşimli terminal arayüzü"),

    # ---- status
    "fs_title": ("FILESYSTEMS", "DOSYA SİSTEMLERİ"),
    "col_mount": ("MOUNT", "BAĞLAMA"),
    "col_type": ("TYPE", "TÜR"),
    "col_size": ("SIZE", "BOYUT"),
    "col_used": ("USED", "KULLANILAN"),
    "col_avail": ("FREE", "BOŞ"),
    "col_use": ("USE", "DOLULUK"),
    "col_inode": ("INODE", "INODE"),
    "dev_title": ("BLOCK DEVICES", "BLOK CİHAZLARI"),
    "warn_title": ("WARNINGS", "UYARILAR"),
    "warn_use": ("{target}: {pct}% full", "{target}: doluluk %{pct}"),
    "warn_inode": ("{target}: {pct}% of inodes used", "{target}: inode kullanımı %{pct}"),
    "no_warnings": ("no complaints. the disk is at peace.", "şikâyet yok. disk huzurlu."),

    # ---- usage
    "scanning": ("scanning {path}…", "{path} taranıyor…"),
    "total": ("total {size}", "toplam {size}"),
    "other_fs": ("[other filesystem]", "[başka dosya sistemi]"),
    "biggest_files": ("BIGGEST FILES", "EN BÜYÜK DOSYALAR"),
    "unreadable": ("{n} entries could not be read (permission denied). run with sudo for the full picture.",
                   "{n} girdi okunamadı (izin yok). tam sonuç için sudo ile çalıştırın."),

    # ---- health
    "st_ok": ("✔ HEALTHY", "✔ SAĞLAM"),
    "st_warn": ("⚠ WATCH IT", "⚠ DİKKAT"),
    "st_fail": ("✖ FAILING", "✖ SORUNLU"),
    "st_unknown": ("? UNKNOWN", "? BİLİNMİYOR"),
    "h_temp": ("temperature {t}°C", "sıcaklık {t}°C"),
    "h_hours": ("powered on {h} h", "çalışma {h} saat"),
    "h_wear": ("wear {p}%", "ömür kullanımı %{p}"),
    "no_smartctl": ("smartctl missing: sudo apt install smartmontools",
                    "smartctl yok: sudo apt install smartmontools"),
    "smart_root": ("reading smart needs root: sudo partition-therapist health",
                   "SMART okumak root gerektirir: sudo partition-therapist health"),
    "smart_unreadable": ("could not read smart: {why}", "SMART okunamadı: {why}"),
    "smart_failed": ("smart overall health self-assessment FAILED", "SMART genel sağlık testi BAŞARISIZ"),
    "nvme_critical": ("nvme critical warning flag: {v}", "NVMe kritik uyarı bayrağı: {v}"),
    "nvme_media": ("nvme media errors: {v}", "NVMe medya hatası: {v}"),
    "wear_high": ("{p}% of rated life used", "ömrün %{p} kadarı kullanıldı"),
    "temp_high": ("running hot: {t}°C", "sıcaklık yüksek: {t}°C"),

    # ---- clean
    "clean_title": ("CLEANUP TARGETS", "TEMİZLİK HEDEFLERİ"),
    "clean_preview": ("(preview only; --apply to clean)", "(yalnızca önizleme; uygulamak için --apply)"),
    "clean_total": ("estimated total: {size}", "toplam tahmini kazanç: {size}"),
    "clean_hint": ("-v shows commands. to clean: sudo partition-therapist clean --apply [target …]",
                   "komutlar için -v. temizlemek için: sudo partition-therapist clean --apply [hedef …]"),
    "clean_more": ("… and {n} more commands", "… ve {n} komut daha"),
    "clean_ask": ("clean {name}? (~{size})", "{name} temizlensin mi? (~{size})"),
    "unknown_target": ("unknown target: {ids}", "bilinmeyen hedef: {ids}"),
    "what_clean": ("cleaning", "temizlik"),
    "t_apt_cache": ("apt cache", "apt önbelleği"),
    "d_apt_cache": ("downloaded .deb packages (/var/cache/apt/archives)",
                    "indirilmiş .deb paketleri (/var/cache/apt/archives)"),
    "t_autoremove": ("unused packages", "kullanılmayan paketler"),
    "d_autoremove": ("apt autoremove: orphaned dependencies and old kernels",
                     "apt autoremove: artık gerekmeyen bağımlılıklar ve eski çekirdekler"),
    "n_packages": ("{n} packages", "{n} paket"),
    "n_kernels": (" ({n} of them old kernel packages)", " ({n} tanesi eski çekirdek paketi)"),
    "t_journal": ("systemd journal", "systemd journal"),
    "d_journal": ("shrink logs to {keep} (now {now})", "logları {keep} sınırına indirir (şu an {now})"),
    "n_journal_unknown": ("size unknown (needs adm group or root)",
                          "boyut okunamadı (adm grubu veya root gerekebilir)"),
    "t_snap": ("old snap revisions", "eski snap revizyonları"),
    "d_snap": ("disabled snap revisions kept around just in case",
               "\"ne olur ne olmaz\" diye saklanan devre dışı snap sürümleri"),
    "n_revisions": ("{n} revisions", "{n} revizyon"),
    "n_no_snap": ("snap is not installed", "snap kurulu değil"),
    "t_docker": ("docker leftovers", "docker artıkları"),
    "d_docker": ("stopped containers, dangling images, build cache (volumes are never touched)",
                 "durmuş container'lar, dangling imajlar, build cache (volume'lara asla dokunmaz)"),
    "n_no_docker": ("docker is not installed", "docker kurulu değil"),
    "n_docker_denied": ("can't reach docker (needs docker group or root)",
                        "docker'a erişilemedi (docker grubu veya root gerekir)"),
    "n_estimate": ("estimate", "tahmini"),
    "t_crash": ("crash dumps", "çökme dökümleri"),
    "d_crash": ("/var/crash/*.crash (apport reports)", "/var/crash/*.crash (apport raporları)"),
    "n_files": ("{n} files", "{n} dosya"),
    "n_file": ("{n} file", "{n} dosya"),
    "t_oldlogs": ("rotated old logs", "döndürülmüş eski loglar"),
    "d_oldlogs": ("*.gz, *.1, *.old files under /var/log", "/var/log altındaki *.gz, *.1, *.old dosyaları"),
    "n_error": ("error: {e}", "hata: {e}"),

    # ---- grow
    "grow_none": ("no unresolved space issues.", "çözülmemiş alan sorunu yok."),
    "grow_root_note": ("lvm needs root to be read; for the full session: sudo partition-therapist grow",
                       "LVM bilgisi root gerektirir; tam seans için: sudo partition-therapist grow"),
    "grow_no_lvm": ("lvm2 is not installed, skipped the lvm check", "lvm2 kurulu değil, LVM kontrolü atlandı"),
    "grow_lvm": ("volume group '{vg}' has free space nobody is using → grow {lv} ({mnt})",
                 "'{vg}' grubunda kimsenin kullanmadığı boş alan var → {lv} ({mnt}) büyütülür"),
    "grow_tail": ("{size} unpartitioned at the end of {disk} → grow {dev}",
                  "{disk} sonunda {size} bölümlenmemiş alan → {dev} büyütülür"),
    "grow_then_lv": (", then {lv} ({mnt})", ", ardından {lv} ({mnt})"),
    "grow_lv_manual": (" (grow the logical volume yourself afterwards)", " (LV büyütmesi elle yapılmalı)"),
    "grow_fs_manual": (" (filesystem '{fs}' can't be grown automatically)",
                       " (dosya sistemi '{fs}' otomatik büyütülemiyor)"),
    "grow_missing": ("missing package: sudo apt install {pkgs}", "eksik paket: sudo apt install {pkgs}"),
    "grow_hint": ("to apply: sudo partition-therapist grow --apply N",
                  "uygulamak için: sudo partition-therapist grow --apply N"),
    "grow_bad_n": ("no such proposal: {n}", "geçersiz numara: {n}"),
    "grow_install_first": ("install the missing packages first: sudo apt install {pkgs}",
                           "önce eksik paketleri kurun: sudo apt install {pkgs}"),
    "grow_warning": ("this changes the partition table / filesystem on {dev}.",
                     "bu işlem {dev} üzerinde bölüm tablosunu/dosya sistemini değiştirir."),
    "grow_type": ("type the device name to confirm ({dev}): ", "onaylamak için cihaz adını yazın ({dev}): "),
    "what_grow": ("growing", "büyütme"),

    # ---- tui
    "tab_status": ("Status", "Durum"),
    "tab_usage": ("Usage", "Kullanım"),
    "tab_health": ("Health", "Sağlık"),
    "tab_clean": ("Clean", "Temizlik"),
    "tab_grow": ("Grow", "Büyütme"),
    "help_status": ("r refresh", "r yenile"),
    "help_usage": ("Enter open · Backspace up · / type a path · r refresh",
                   "Enter gir · Backspace üst dizin · / yol yaz · r yenile"),
    "help_clean": ("Space select · a apply · r refresh", "Boşluk seç · a uygula · r yenile"),
    "help_grow": ("Enter/a apply · r refresh", "Enter/a uygula · r yenile"),
    "help_common": ("1-5/Tab switch · L language · q quit", "1-5/Tab sekme · L dil · q çıkış"),
    "who_root": ("root", "root"),
    "who_user": ("user (read-only)", "kullanıcı (salt okunur)"),
    "loading": ("loading…", "yükleniyor…"),
    "n_entries": ("{n} entries", "{n} girdi"),
    "scanning_n": ("scanning… {n}", "taranıyor… {n}"),
    "error": ("error: {e}", "hata: {e}"),
    "selected": ("selected: {n} targets, estimated {size}", "seçili: {n} hedef, tahmini {size}"),
    "pick_first": (" select targets with Space first.", " önce Boşluk ile hedef seçin."),
    "tui_root": (" {what} needs root: sudo partition-therapist tui", " {what} root gerektirir: sudo partition-therapist tui"),
    "will_clean": ("these will be cleaned:", "şu hedefler temizlenecek:"),
    "total_approx": ("total ~{size}", "toplam ~{size}"),
    "continue_q": ("continue? {yn}", "devam? {yn}"),
    "commands": ("commands:", "çalışacak komutlar:"),
    "type_to_confirm": ("type '{dev}' to confirm: ", "onay için '{dev}' yazın: "),
    "path_prompt": (" path: ", " yol: "),
    "done_enter": ("✔ done. press Enter…", "✔ tamamlandı. devam için Enter…"),
    "fail_enter": ("✖ finished with errors. press Enter…", "✖ hata ile bitti. devam için Enter…"),
    "install_first": (" install first: sudo apt install {pkgs}", " önce kurun: sudo apt install {pkgs}"),
}
