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


# argparse's own words, for --lang tr. keys are argparse's english strings (python 3.10 to 3.14).
ARGPARSE_TR = {
    "usage: ": "kullanım: ",
    "positional arguments": "argümanlar",
    "options": "seçenekler",
    "show this help message and exit": "bu yardımı göster ve çık",
    "%(prog)s: error: %(message)s\n": "%(prog)s: hata: %(message)s\n",
    "invalid choice: %(value)r (choose from %(choices)s)": "geçersiz seçim: %(value)r (seçenekler: %(choices)s)",
    "invalid choice: %(value)r, maybe you meant %(closest)r? ": "geçersiz seçim: %(value)r, %(closest)r mı demek istedin? ",
    "the following arguments are required: %s": "şu argümanlar gerekli: %s",
    "unrecognized arguments: %s": "tanınmayan argümanlar: %s",
    "expected one argument": "bir değer bekleniyordu",
    "invalid %(type)s value: %(value)r": "geçersiz değer: %(value)r (sayı bekleniyordu)",
    "argument %(argument_name)s: %(message)s": "%(argument_name)s: %(message)s",
    "ambiguous option: %(option)s could match %(matches)s": "belirsiz seçenek: %(option)s, şunlardan biri olabilir: %(matches)s",
}

MSG: dict[str, tuple[str, str]] = {
    # ---- general
    "app_desc": ("disk management for ubuntu 22.04/24.04 and debian 12 servers. it listens. it cleans. it never judges.",
                 "ubuntu 22.04/24.04 ve debian 12 sunucuları için disk yönetimi. dinler, temizler, yargılamaz."),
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
    "h_watch": ("how fast each filesystem is filling up, from a daily diary",
                "her dosya sisteminin ne hızla dolduğu, günlük bir defterden"),
    "h_prom": ("also write metrics for node_exporter's textfile collector to FILE (- for stdout)",
               "node_exporter'ın textfile collector'ı için metrikleri de FILE'a yaz (stdout için -)"),
    "h_record": ("write today's page of the diary (for a timer or cron)",
                 "defterin bugünkü sayfasını yaz (zamanlayıcı ya da cron için)"),
    "h_watch_days": ("exit 1 if something fills up within N days (default 14)",
                     "N gün içinde dolacak bir şey varsa 1 ile çık (varsayılan 14)"),
    "h_help": ("this page, or one command up close", "bu sayfa, ya da tek bir komut yakından"),
    "help_metavar": ("COMMAND", "KOMUT"),
    "help_ex": ("that's a different kind of therapist. this one only does disks.\n"
                "(but if it helps: it's not you, it's the inode table.)",
                "o başka bir terapistin alanı. bu sadece disklere bakıyor.\n"
                "(ama işe yarayacaksa: sorun sende değil, inode tablosunda.)"),
    "h_version": ("which therapist you're seeing", "hangi terapistle görüştüğün"),
    "help_commands": ("commands", "komutlar"),
    "help_unknown": ("no such session: {cmd}. there are: {cmds}", "böyle bir seans yok: {cmd}. olanlar: {cmds}"),
    "help_epilog": ("""examples:
  therapist                      the tui, when you're at a terminal
  therapist status               how is everyone feeling
  therapist clean -v             what it could let go of. this only looks
  sudo therapist clean --apply   letting go, with consent, one target at a time
  sudo therapist grow            the part of itself it never knew it had
  therapist reflect              what it thinks you should think about
  therapist watch                how fast things are getting worse
  therapist history              what you let go of, and what came back
  therapist help clean           more about one of them
  therapist --demo               a made-up patient, for trying it out

it never shrinks anything, including you. it won't text your ex either,
no matter how much space that would free up.""", """örnekler:
  therapist                      terminaldeysen tui açılır
  therapist status               herkes nasıl hissediyor
  therapist clean -v             nelerden vazgeçebilir. sadece bakar
  sudo therapist clean --apply   rızayla, hedef hedef vazgeçmek
  sudo therapist grow            kendisinde olduğunu bilmediği kısım
  therapist reflect              üzerine düşünmen gerektiğini düşündükleri
  therapist watch                işler ne hızla kötüye gidiyor
  therapist history              nelerden vazgeçtin, hangileri geri geldi
  therapist help clean           bunlardan biri hakkında daha fazlası
  therapist --demo               denemek için uydurma bir hasta

hiçbir şeyi küçültmez, seni de. eski sevgiline de mesaj atmaz,
ne kadar yer açılacak olsa bile."""),
    "h_tui": ("interactive terminal interface", "etkileşimli terminal arayüzü"),

    # ---- status
    "fs_title": ("FILESYSTEMS", "DOSYA SİSTEMLERİ"),
    "col_mount": ("MOUNT", "BAĞLAMA"),
    "col_type": ("TYPE", "TÜR"),
    "col_size": ("SIZE", "BOYUT"),
    "col_used": ("USED", "KULLANILAN"),
    "col_avail": ("FREE", "BOŞ"),
    "col_use": ("USE", "DOLULUK"),
    "col_trend": ("TREND", "GİDİŞAT"),
    "col_inode": ("INODE", "INODE"),
    "dev_title": ("BLOCK DEVICES", "BLOK CİHAZLARI"),
    "warn_title": ("WARNINGS", "UYARILAR"),
    "warn_use": ("{target}: {pct}% full", "{target}: doluluk %{pct}"),
    "warn_inode": ("{target}: {pct}% of inodes used (`therapist usage -i {target}` says where)",
                   "{target}: inode kullanımı %{pct} (nereye gittiğini `therapist usage -i {target}` söyler)"),
    "warn_raid_degraded": ("{md} ({level}) is degraded: {up} of {total} disks [{map}]",
                           "{md} ({level}) eksik çalışıyor: {total} diskten {up} tanesi [{map}]"),
    "warn_raid_failed": (", failed: {devs}", ", arızalı: {devs}"),
    "warn_raid_sync_tail": (", {action} {pct}%", ", {action} %{pct}"),
    "warn_raid_sync": ("{md} ({level}) is busy: {action} {pct}%. let it finish before you add to its worries",
                       "{md} ({level}) meşgul: {action} %{pct}. derdine dert eklemeden önce bitmesini bekle"),
    "warn_raid_inactive": ("{md} is inactive: assembled but not running", "{md} etkin değil: toplanmış ama çalışmıyor"),
    "warn_forecast": ("{target} fills up in ~{days} days at this rate (+{rate}/day)",
                      "{target} bu gidişle ~{days} gün içinde doluyor (günde +{rate})"),
    "watch_title": ("TRENDS (last {days} days)", "GİDİŞAT (son {days} gün)"),
    "watch_samples": ("diary: {path}, pages so far: {n}", "defter: {path}, şimdiye kadar sayfa: {n}"),
    "watch_empty": ("no diary yet. the therapist can't see a trend in one visit. start taking notes:",
                    "henüz defter yok. terapist tek seansta gidişat göremez. not almaya başla:"),
    "watch_empty_cron": ("(no systemd? `sudo therapist watch --record` once a day from cron does the same)",
                         "(systemd yok mu? cron'dan günde bir `sudo therapist watch --record` aynı işi görür)"),
    "watch_prom_written": ("metrics → {path}", "metrikler → {path}"),
    "watch_recorded": ("noted: {n} filesystems → {path}", "not alındı: {n} dosya sistemi → {path}"),
    "watch_demo_record": ("(demo) the diary is made up; nothing was written.",
                          "(demo) defter uydurma; hiçbir şey yazılmadı."),
    "trend_filling": ("+{rate}/day, full in ~{days} days (around {date})",
                      "günde +{rate}, ~{days} gün içinde dolu ({date} civarı)"),
    "arrow_days": ("{days} days", "{days} gün"),
    "arrow_day": ("1 day", "1 gün"),
    "trend_steady": ("steady. nothing to report", "sabit. anlatacak bir şey yok"),
    "trend_shrinking": ("-{rate}/day. getting lighter", "günde -{rate}. hafifliyor"),
    "trend_unknown": ("not enough diary yet: {n} of 3 pages, spread over at least a day",
                      "henüz yeterli defter yok: 3 sayfanın {n} tanesi var, en az bir güne yayılmış olmalı"),
    "raid_title": ("RAID (mdadm)", "RAID (mdadm)"),
    "raid_ok": ("✔ in sync", "✔ senkron"),
    "raid_degraded": ("✖ degraded", "✖ eksik"),
    "raid_syncing": ("⟳ {action} {pct}%", "⟳ {action} %{pct}"),
    "raid_inactive": ("✖ inactive", "✖ etkin değil"),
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
    "st_virtual": ("· VIRTUAL  no smart in here; the host's disks are the host's problem",
                   "· SANAL  burada SMART yok; host'un diskleri host'un derdi"),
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
    "wear_high": ("{p}% of rated life used: start shopping, calmly", "ömrün %{p} kadarı kullanıldı: sakince alışverişe başla"),
    "wear_over": ("{p}% of rated life used: living on borrowed time. back it up",
                  "ömrün %{p} kadarı kullanıldı: artık ödünç zamanda. yedeğini al"),
    "nvme_spare": ("spare blocks at {v}%, at or below the {t}% the maker calls the end",
                   "yedek bloklar %{v}, üreticinin son dediği %{t} sınırında ya da altında"),
    "h_written": ("{size} written", "{size} yazıldı"),
    "temp_high": ("running hot: {t}°C", "sıcaklık yüksek: {t}°C"),

    # ---- clean
    "clean_title": ("CLEANUP TARGETS", "TEMİZLİK HEDEFLERİ"),
    "clean_preview": ("(preview only; --apply to clean)", "(yalnızca önizleme; uygulamak için --apply)"),
    "clean_total": ("estimated total: {size}", "toplam tahmini kazanç: {size}"),
    "clean_hint": ("-v shows commands. to clean: sudo partition-therapist clean --apply [target …]",
                   "komutlar için -v. temizlemek için: sudo partition-therapist clean --apply [hedef …]"),
    "clean_more": ("… and {n} more commands", "… ve {n} komut daha"),
    "clean_done": ("✓ {name}: done. estimated ~{size}, the disk says {freed}. record: {log}",
                   "✓ {name}: bitti. tahmin ~{size}, diske göre {freed}. kayıt: {log}"),
    "clean_freed_total": ("freed in total, according to the disk: {freed}", "diske göre toplam boşalan: {freed}"),
    "clean_done_demo": ("✓ {name}: done (~{size}), on the fake patient", "✓ {name}: bitti (~{size}), sahte hastada"),
    "clean_failed": ("✖ {name}: didn't finish. what ran and how it ended: {log}",
                     "✖ {name}: tamamlanmadı. ne çalıştı, nasıl bitti: {log}"),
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
    "t_snap_unused": ("unused snap runtimes", "kullanılmayan snap'ler"),
    "n_snaps": ("{n} snaps", "{n} snap"),
    "n_runtimes": ("{n} runtimes", "{n} çalışma zamanı"),
    "d_snap_unused": ("gnome/mesa/theme snaps no app plugs into, and bases nothing is built on",
                      "hiçbir uygulamanın bağlanmadığı gnome/mesa/tema snap'leri ve kimsenin kullanmadığı tabanlar"),
    "t_flatpak_unused": ("unused flatpak runtimes", "kullanılmayan flatpak'ler"),
    "d_flatpak_unused": ("runtimes and extensions no installed app needs (flatpak uninstall --unused)",
                         "kurulu hiçbir uygulamanın ihtiyaç duymadığı çalışma zamanları (flatpak uninstall --unused)"),
    "n_no_flatpak": ("flatpak is not installed", "flatpak kurulu değil"),
    "t_orphan_headers": ("orphaned kernel headers", "sahipsiz çekirdek başlıkları"),
    "d_orphan_headers": ("header packages whose kernel was already removed",
                         "çekirdeği zaten kaldırılmış başlık paketleri"),
    "t_dev_caches": ("developer caches", "geliştirici önbellekleri"),
    "d_dev_caches": ("pip, uv, npm, yarn, go, gradle, cargo download caches; rebuilt on the next install",
                     "pip, uv, npm, yarn, go, gradle, cargo indirme önbellekleri; bir sonraki kurulumda yeniden oluşur"),

    # ---- reflect
    "h_reflect": ("things worth thinking about (never deletes anything)",
                  "üzerine düşünmeye değer şeyler (hiçbir şeyi silmez)"),
    "r_cache_rebuilt": ("rebuilt on demand, nobody misses it", "gerektikçe yeniden oluşur, kimse özlemez"),
    "r_pio_cache": ("platformio caches", "platformio önbellekleri"),
    "r_pio_cache_detail": ("downloads and temporary files kept after installing. prune also drops packages no platform needs",
                           "kurulumdan sonra kalan indirmeler ve geçici dosyalar. prune, hiçbir platformun istemediği paketleri de atar"),
    "r_pio_build": ("platformio build output {path}", "platformio derleme çıktısı {path}"),
    "r_build": ("build output {path}", "derleme çıktısı {path}"),
    "r_build_detail": ("last built {days} days ago · the next build makes it again",
                       "en son {days} gün önce derlenmiş · bir sonraki derleme yeniden oluşturur"),
    "r_vscode_ext": ("old {editor} extension folders ({n})", "eski {editor} eklenti klasörleri ({n})"),
    "r_vscode_ext_detail": ("updated or uninstalled, still on disk: {names}",
                            "güncellenmiş ya da kaldırılmış, hâlâ diskte: {names}"),
    "r_old_versions": ("old {app} versions ({n})", "eski {app} sürümleri ({n})"),
    "r_old_versions_detail": ("the one {link} points at ({current}) stays", "{link}'in gösterdiği ({current}) kalıyor"),
    "r_avd": ("android emulator {name}", "android emülatörü {name}"),
    "r_avd_detail": ("not started for {days} days", "{days} gündür açılmamış"),
    "reflect_no_steps": ("nothing to run for this one", "bunun için çalıştırılacak bir şey yok"),
    "reflect_needs_root": ("needs root: run it with sudo", "root gerektiriyor: sudo ile çalıştır"),
    "reflect_unsafe": ("refused: {path} is not inside your home", "reddedildi: {path} senin home dizininde değil"),
    "reflect_pick": ("which ones? numbers, separated by spaces (empty: none): ",
                     "hangileri? numaralar, boşlukla ayır (boş: hiçbiri): "),
    "reflect_ask": ("run it?", "çalıştırılsın mı?"),
    "reflect_not_now": ("[{i}] {title}: not now. {why}", "[{i}] {title}: şimdi olmaz. {why}"),
    "reflect_bad_n": ("there is no note {n}", "{n} numaralı not yok"),
    "reflect_ran_demo": ("✓ [{i}] {title}: done, on the fake patient", "✓ [{i}] {title}: bitti, sahte hastada"),
    "reflect_ran": ("✓ [{i}] {title}: done. the disk says {freed}", "✓ [{i}] {title}: bitti. diske göre {freed}"),
    "reflect_failed": ("✖ [{i}] {title}: didn't finish. what ran and how it ended: {log}",
                       "✖ [{i}] {title}: tamamlanmadı. ne çalıştı, nasıl bitti: {log}"),
    "h_reflect_apply": ("run the commands of these notes, by number; each one asks first. no numbers: pick from the list",
                        "bu notların komutlarını numarayla çalıştır; her biri önce sorar. numarasız: listeden seç"),
    "reflect_title": ("SESSION NOTES", "SEANS NOTLARI"),
    "reflect_none": ("nothing to reflect on. the disk is at peace with its choices.",
                     "üzerine düşünecek bir şey yok. disk seçimleriyle barışık."),
    "reflect_footer": ("nothing here runs by itself. `reflect --apply 2 5` runs the ones you pick, each after asking.",
                       "burada hiçbir şey kendiliğinden çalışmaz. `reflect --apply 2 5` seçtiklerini çalıştırır, her birini önce sorar."),
    "dialog_more": ("  … and {n} more lines", "  … ve {n} satır daha"),
    "reflect_will": ("these will run, in this order:", "şunlar çalışacak, bu sırayla:"),
    "reflect_footer_tui": ("space picks, a runs the picked ones after asking. nothing runs by itself.",
                           "boşluk seçer, a seçilenleri sorduktan sonra çalıştırır. hiçbir şey kendiliğinden çalışmaz."),
    "r_venv": ("python environment {path}", "python ortamı {path}"),
    "r_node": ("node_modules {path}", "node_modules {path}"),
    "r_env_detail": ("created {days} days ago", "{days} gün önce oluşturulmuş"),
    "r_env_lock": ("{lock} is next to it, so it can be rebuilt", "yanında {lock} var, yeniden kurulabilir"),
    "r_env_nolock": ("no lock file next to it: save the package list before deleting",
                     "yanında kilit dosyası yok: silmeden önce paket listesini kaydet"),
    "r_app_cache": ("{app} cache", "{app} önbelleği"),
    "r_app_running": ("{app} is running: close it first", "{app} açık: önce kapat"),
    "r_app_closed": ("{app} is closed: safe to delete", "{app} kapalı: silmek güvenli"),
    "r_download": ("download {name}", "indirilen dosya {name}"),
    "r_download_detail": ("{days} days in {dir}", "{days} gündür {dir} içinde"),
    "r_dl_copies": ("{n} files downloaded more than once", "birden çok kez indirilmiş {n} dosya"),
    "r_dl_copies_detail": ("byte for byte the same as another file in {dir}: {names}; the original of each of the {kept} stays",
                           "{dir} içindeki başka bir dosyayla bayt bayt aynı: {names}; {kept} dosyanın asılları kalır"),
    "r_forgotten": ("{n} downloads untouched for a year in {dir}", "{dir} içinde bir yıldır dokunulmamış {n} dosya"),
    "r_forgotten_detail": ("nobody opened or changed them since. the oldest: {oldest}, {days} days",
                           "o zamandan beri açılmamış da değişmemiş de. en eskisi: {oldest}, {days} gün"),
    "r_forgotten_trash": ("to the trash, so you can still change your mind", "çöpe gider, fikrini değiştirebilirsin"),
    "r_forgotten_rm": ("no gio here, so they're deleted for good", "burada gio yok, kalıcı olarak silinir"),
    "r_trash": ("trash", "çöp kutusu"),
    "r_trash_detail": ("deleted, but not gone", "silinmiş ama gitmemiş"),
    "r_kernels": ("{n} spare kernels", "{n} yedek çekirdek"),
    "r_kernels_detail": ("{list}; one spare is a good idea, more is nostalgia",
                         "{list}; bir yedek iyi fikir, fazlası nostalji"),
    "r_flatpak_gl": ("flatpak apps have no gpu driver for nvidia {v}",
                     "flatpak uygulamalarının nvidia {v} için gpu sürücüsü yok"),
    "r_flatpak_gl_detail": ("they fall back to software rendering until the matching extension is installed",
                            "uygun eklenti kurulana kadar yazılımsal çizime düşerler"),
    "r_pio": ("platformio platform {name}", "platformio platformu {name}"),
    "r_dup": ("{n} copies of {name}", "{name} dosyasından {n} kopya"),
    "r_dup_detail": ("byte for byte the same. keeps the oldest, {keep}; the rest: {copies}",
                     "bayt bayt aynı. en eskisi kalır, {keep}; gerisi: {copies}"),
    "r_game": ("steam game {name}", "steam oyunu {name}"),
    "r_game_detail": ("last played {days} days ago. steam remembers your saves, mostly",
                      "en son {days} gün önce oynanmış. kayıtlarını steam hatırlar, çoğunlukla"),
    "r_game_never": ("installed, never played. the backlog is a lifestyle",
                     "kurulmuş, hiç oynanmamış. bitmeyen oyun listesi bir yaşam tarzı"),
    "r_log": ("log file {path}", "log dosyası {path}"),
    "r_log_detail": ("one file, this big, usually means something is shouting. read its last lines before you silence it",
                     "tek dosyanın bu kadar büyümesi genelde bir şeyin bağırdığı anlamına gelir. susturmadan önce son satırlarını oku"),
    "r_docker": ("{n} docker images nothing uses", "hiçbir şeyin kullanmadığı {n} docker image"),
    "r_docker_detail": ("no container uses them, not even a stopped one, and the newest arrived {days} days ago: {names}",
                        "durmuş olanı dahil hiçbir container kullanmıyor, en yenisi {days} gün önce gelmiş: {names}"),
    "r_pio_detail": ("no platformio.ini under your home uses it; its toolchains stay installed",
                     "ev dizinindeki hiçbir platformio.ini kullanmıyor; araç zincirleri kurulu duruyor"),
    "tab_reflect": ("Reflect", "Düşün"),
    "help_reflect": ("Space select · a run · i ignore · r refresh", "Boşluk seç · a çalıştır · i yok say · r yenile"),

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
    "tab_watch": ("Watch", "Seyir"),
    "chart_ago": ("{n} days ago", "{n} gün önce"),
    "chart_today": ("today", "bugün"),
    "chart_ahead": ("+{n} days", "+{n} gün"),
    "help_status": ("r refresh", "r yenile"),
    "help_usage": ("Enter open · Backspace up · / type a path · i inodes · r refresh",
                   "Enter gir · Backspace üst dizin · / yol yaz · i inode · r yenile"),
    "help_clean": ("Space select · a apply · r refresh", "Boşluk seç · a uygula · r yenile"),
    "help_grow": ("Enter/a apply · r refresh", "Enter/a uygula · r yenile"),
    "help_common": ("1-7/Tab switch · L language · q quit", "1-7/Tab sekme · L dil · q çıkış"),
    "who_root": ("root", "root"),
    "who_user": ("user (changes need sudo)", "kullanıcı (değişiklik için sudo)"),
    "loading": ("loading…", "yükleniyor…"),
    "n_entries": ("{n} entries", "{n} girdi"),
    "scanning_n": ("scanning… {n}", "taranıyor… {n}"),
    "error": ("error: {e}", "hata: {e}"),
    "selected_notes": ("picked: {n} notes, about {size} to let go", "seçili: {n} not, yaklaşık {size} açılacak"),
    "grow_now": ("now", "şimdi"),
    "grow_after": ("after", "sonra"),
    "grow_others": ("everyone else", "diğerleri"),
    "grow_unused": ("unused", "boşta"),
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

    # ---- deleted but still open
    "del_title": ("DELETED BUT STILL OPEN (df counts these, du can't see them)",
                  "SİLİNMİŞ AMA HÂLÂ AÇIK (df sayar, du göremez)"),
    "del_more": (", and {n} more", " ve {n} süreç daha"),
    "del_restart": ("sudo systemctl restart {unit}", "sudo systemctl restart {unit}"),
    "del_close": ("close or restart {name}", "{name} uygulamasını kapat ya da yeniden başlat"),
    "del_own_only": ("(only your own processes: sudo sees the rest)", "(yalnızca kendi süreçlerin: gerisini sudo görür)"),
    "warn_deleted": ("{target}: {size} is held by deleted files that are still open",
                     "{target}: {size}, silinmiş ama hâlâ açık dosyalarda tutuluyor"),

    # ---- ai models, conda
    "r_ollama": ("ollama model {name}", "ollama modeli {name}"),
    "r_ollama_detail": ("pulled {days} days ago. `ollama pull {name}` brings it back (not for models you made yourself)",
                        "{days} gün önce indirilmiş. `ollama pull {name}` geri getirir (kendi yaptığın modeller hariç)"),
    "r_hf_models": ("hugging face model {name}", "hugging face modeli {name}"),
    "r_hf_datasets": ("hugging face dataset {name}", "hugging face veri kümesi {name}"),
    "r_hf_detail": ("downloaded {days} days ago. downloads again the next time code asks for it",
                    "{days} gün önce indirilmiş. bir kod istediğinde yeniden iner"),
    "r_conda_env": ("conda environment {path}", "conda ortamı {path}"),
    "r_conda_detail": ("packages last changed {days} days ago. the list of them is saved to {file} first",
                       "paketleri en son {days} gün önce değişmiş. önce listesi {file} dosyasına yazılır"),
    "r_conda_noconda": ("packages last changed {days} days ago. conda itself is gone, so no list can be saved",
                        "paketleri en son {days} gün önce değişmiş. conda'nın kendisi yok, liste kaydedilemez"),
    "r_conda_pkgs": ("conda package downloads {path}", "conda paket indirmeleri {path}"),
    "r_conda_pkgs_detail": ("archives already unpacked. environments keep working",
                            "zaten açılmış arşivler. ortamlar çalışmaya devam eder"),

    # ---- reflect: don't ask again
    "h_ignore": ("stop mentioning these notes", "bu notlardan bir daha söz etme"),
    "h_ignored": ("list what you asked not to hear about", "bir daha duymak istemediklerini listele"),
    "h_unignore": ("bring back entries from the --ignored list", "--ignored listesindekileri geri getir"),
    "reflect_ignored": ("won't mention again: {title}", "bir daha söz edilmeyecek: {title}"),
    "reflect_ignored_hint": ("changed your mind? `therapist reflect --ignored`",
                             "fikrin mi değişti? `therapist reflect --ignored`"),
    "reflect_unignored": ("back on the list: {what}", "listeye geri döndü: {what}"),
    "reflect_nothing_ignored": ("nothing is ignored.", "yok sayılan bir şey yok."),
    "reflect_hidden": ("{n} hidden because you asked (`reflect --ignored`)",
                       "{n} tanesi sen istediğin için gizli (`reflect --ignored`)"),

    # ---- usage --inodes
    "h_inodes": ("count files and directories instead of bytes (where did the inodes go)",
                 "bayt yerine dosya ve dizin say (inode'lar nereye gitti)"),
    "total_files": ("{n} files and directories", "{n} dosya ve dizin"),

    # ---- history
    "h_history": ("what you let go of, when, and what came back", "nelerden ne zaman vazgeçtin ve hangileri geri geldi"),
    "hist_title": ("PAST SESSIONS", "GEÇMİŞ SEANSLAR"),
    "hist_none": ("nothing yet. you haven't let go of anything together.",
                  "henüz bir şey yok. birlikte hiçbir şeyden vazgeçmediniz."),
    "hist_failed": ("didn't finish", "yarım kaldı"),
    "hist_more": ("… and {n} older (-n shows more)", "… ve daha eski {n} kayıt (-n ile fazlası)"),
    "hist_total": ("{n} cleanups, {size} measured by the disk", "{n} temizlik, diskin ölçtüğü: {size}"),
    "hist_estimate": ("~ is an estimate: older versions didn't always measure",
                      "~ tahmindir: eski sürümler her zaman ölçmüyordu"),
    "hist_back_title": ("BACK AGAIN", "GERİ GELENLER"),
    "hist_days": ("{days} days after you cleaned it", "temizledikten {days} gün sonra"),
    "hist_today": ("within a day of cleaning it", "temizleyeli bir gün olmadan"),
    "hist_rate": (", about {rate} a day", ", günde yaklaşık {rate}"),

    # ---- snapshots, and the part ext4 keeps for root
    "fs_reserved": ("free, but kept for root by ext4: {list}", "boş ama ext4 root'a ayırmış: {list}"),
    "r_timeshift": ("{n} timeshift snapshots", "{n} Timeshift anlık görüntüsü"),
    "r_btrfs_snaps": ("{n} btrfs snapshots on {mount}", "{mount} üzerinde {n} btrfs anlık görüntüsü"),
    "r_lvm_snaps": ("{n} lvm snapshots ({names})", "{n} LVM anlık görüntüsü ({names})"),
    "r_zfs_snaps": ("{n} zfs snapshots", "{n} ZFS anlık görüntüsü"),
    "r_snap_detail": ("oldest: {oldest}. deleted files stay on the disk while a snapshot remembers them. keep the ones you'd go back to",
                      "en eskisi: {oldest}. bir anlık görüntü hatırladıkça silinen dosyalar diskte kalır. geri döneceklerini tut"),
    "r_snap_nosize": ("with sudo it can tell the size", "boyutunu sudo ile söyleyebilir"),
    "r_reserve": ("ext4 keeps {size} of {target} for root", "ext4, {target} üzerinde {size} yeri root'a ayırıyor"),
    "r_reserve_detail": ("useful on a system disk, mostly idle on a data disk. this leaves 1%; `tune2fs -m 5` puts it back",
                         "sistem diskinde işe yarar, veri diskinde çoğu zaman boş durur. bu %1 bırakır; `tune2fs -m 5` geri alır"),

    # ---- watch: desktop notifications
    "h_notify": ("desktop notifications when a disk gets worse: on, off, or test. check is what the hourly timer runs",
                 "disk kötüleşince masaüstü bildirimi: on (aç), off (kapat) ya da test (dene). check, saatlik zamanlayıcının çalıştırdığı"),
    "notify_t_crit": ("The disk is almost full", "Disk dolmak üzere"),
    "notify_t_warn": ("The disk is filling up", "Disk doluyor"),
    "notify_t_inodes": ("Running out of inodes", "Inode'lar tükeniyor"),
    "notify_t_raid": ("RAID needs attention", "RAID ilgi bekliyor"),
    "notify_t_test": ("The therapist can reach you", "Terapist sana ulaşabiliyor"),
    "notify_test": ("this is only a test. next time it's about the disk.",
                    "bu yalnızca bir deneme. bir dahaki sefere konu disk olacak."),
    "notify_space": ("{target} is {pct}% full, {free} left.", "{target} %{pct} dolu, {free} kaldı."),
    "notify_days": ("Full in ~{days} days at this rate.", "Bu hızla ~{days} günde dolar."),
    "notify_today": ("Full within a day at this rate.", "Bu hızla bir gün içinde dolar."),
    "notify_hint": ("What could go: therapist clean -v", "Neler silinebilir: therapist clean -v"),
    "notify_wrote": ("wrote {path}", "yazıldı: {path}"),
    "notify_on": ("notifications are on: an hourly look, and a word only when something gets worse.",
                  "bildirimler açık: saatte bir bakar, yalnızca bir şey kötüleşince konuşur."),
    "notify_off": ("notifications are off.", "bildirimler kapandı."),
    "notify_not_on": ("notifications weren't on.", "bildirimler zaten açık değildi."),
    "notify_sent": ("notifications sent: {n}", "gönderilen bildirim: {n}"),
    "notify_quiet": ("nothing new to tell you.", "sana söyleyecek yeni bir şey yok."),
    "notify_failed": ("the desktop didn't take the notification. are you in a graphical session?",
                      "masaüstü bildirimi almadı. grafik oturumda mısın?"),
    "notify_missing": ("notify-send is missing: sudo apt install libnotify-bin",
                       "notify-send yok: sudo apt install libnotify-bin"),
    "notify_root": ("without sudo, please: notifications belong to your own desktop session, and root doesn't have one.",
                    "sudo'suz lütfen: bildirimler senin masaüstü oturumuna gider, root'un masaüstü yok."),
    "notify_demo": ("(demo) no real desktop was disturbed.", "(demo) gerçek bir masaüstü rahatsız edilmedi."),

    # ---- watch: what grew
    "grew_days": ("grew in the last {days} days: {what}", "son {days} günde büyüyenler: {what}"),
    "grew_day": ("grew in the last {days} day: {what}", "son {days} günde büyüyen: {what}"),
    "grew_needs_root": ("`sudo therapist watch` also sees what grew outside your home",
                         "ev klasörünün dışında neyin büyüdüğünü `sudo therapist watch` söyler"),
}
