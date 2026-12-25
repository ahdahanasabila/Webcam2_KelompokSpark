"""Webcam + Google Drive Desktop, tanpa Google Cloud / API.

Kiri : gambar langsung dari webcam, bisa difoto.
Kanan: isi folder Google Drive di komputer ini, bisa dibuka dan dilihat.

Pasang : pip install opencv-python pillow
Jalan  : python webcam_drive.py
"""
import os
import queue
import string
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import cv2
from PIL import Image, ImageOps, ImageTk

# ---- Pengaturan -----------------------------------------------------------
FOLDER_DRIVE = ""      # Kosong = dicari otomatis. Contoh: r"H:\My Drive"
NOMOR_KAMERA = 0       # Ganti 1 atau 2 kalau yang terbuka kamera lain
FOLDER_FOTO = Path(__file__).resolve().parent / "hasil_webcam"
# ---------------------------------------------------------------------------

NAMA_DRIVE = ("My Drive", "Drive Saya")
GAMBAR = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp"}
TEKS = {".txt", ".csv", ".json", ".md", ".log", ".srt", ".py"}
UKURAN = (560, 420)


def cari_folder_drive():
    """Cari folder Google Drive Desktop; None kalau tidak ketemu."""
    if FOLDER_DRIVE:
        return Path(FOLDER_DRIVE) if Path(FOLDER_DRIVE).is_dir() else None
    induk = [Path.home(), Path.home() / "Google Drive"]
    if os.name == "nt":
        induk = [Path(f"{huruf}:\\") for huruf in string.ascii_uppercase[2:]] + induk
    for tempat in induk:
        for nama in NAMA_DRIVE:
            try:
                if (tempat / nama).is_dir():
                    return tempat / nama
            except OSError:
                pass
    return None


def isi_folder(folder):
    """Daftar isi folder: subfolder dulu, lalu file, urut nama."""
    isi = [(p, p.is_dir()) for p in folder.iterdir()
           if not p.name.startswith(".") and p.name.lower() != "desktop.ini"]
    return sorted(isi, key=lambda x: (not x[1], x[0].name.lower()))


def baca_file(path):
    """Ambil data file Drive: ("gambar", Image) atau ("teks", str)."""
    jenis = path.suffix.lower()
    if jenis in GAMBAR:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail(UKURAN)
        return "gambar", im
    if jenis in TEKS:
        with open(path, "rb") as f:
            return "teks", f.read(100_000).decode("utf-8-sig", errors="replace")
    return "teks", "Pratinjau tidak tersedia.\nKlik dua kali untuk membuka file ini."


def simpan_foto(frame, folder):
    folder.mkdir(parents=True, exist_ok=True)
    tujuan = folder / f"webcam_{datetime.now():%Y%m%d_%H%M%S_%f}.jpg"
    ok, data = cv2.imencode(".jpg", frame)
    if not ok:
        raise OSError("Gambar gagal diubah ke JPG")
    tujuan.write_bytes(data.tobytes())
    return tujuan


def buka_di_komputer(path):
    if os.name == "nt":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


class Webcam:
    """Membaca webcam di thread sendiri supaya jendela tidak macet."""

    def __init__(self, nomor):
        self.nomor = nomor
        self.frame = None
        self.status = "Membuka webcam..."
        self.jalan = True
        self.thread = threading.Thread(target=self._baca, daemon=True)
        self.thread.start()

    def _baca(self):
        kamera = None
        try:
            kamera = cv2.VideoCapture(self.nomor, cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY)
            gagal = 0
            while self.jalan and gagal < 50:
                ok, frame = kamera.read()
                if ok:
                    self.frame, gagal = frame, 0
                else:
                    gagal += 1
                    time.sleep(0.05)
        except Exception as e:
            print("Kesalahan webcam:", e)
        finally:
            if kamera is not None:
                kamera.release()
            self.frame = None
            self.status = ("Webcam tidak terbaca.\nTutup aplikasi lain yang memakai kamera,\n"
                           "atau ganti NOMOR_KAMERA di dalam program.")

    def tutup(self):
        self.jalan = False
        self.thread.join(timeout=2)


class Aplikasi:
    def __init__(self, root):
        self.root = root
        self.hasil = queue.Queue()   # hasil kerja thread, diambil oleh jendela
        self.tugas = {}              # nomor permintaan terakhir per jenis
        self.isi = []
        self.akar = self.folder = None
        root.title("Webcam + Google Drive")
        root.protocol("WM_DELETE_WINDOW", self.tutup)

        kiri = ttk.LabelFrame(root, text="Webcam", padding=8)
        kiri.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        self.kosong = ImageTk.PhotoImage(Image.new("RGB", UKURAN, "#222"))
        self.layar = tk.Label(kiri, image=self.kosong, compound="center", fg="white")
        self.layar.pack()
        ttk.Button(kiri, text="Ambil foto (Spasi)", command=self.foto,
                   takefocus=False).pack(pady=8)
        self.ke_drive = tk.BooleanVar(value=False)
        ttk.Checkbutton(kiri, text="Simpan foto ke folder Drive yang sedang dibuka",
                        variable=self.ke_drive, takefocus=False).pack()
        self.info = ttk.Label(kiri, wraplength=UKURAN[0])
        self.info.pack(pady=4)

        kanan = ttk.LabelFrame(root, text="Google Drive", padding=8)
        kanan.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        baris = ttk.Frame(kanan)
        baris.pack(fill="x")
        for teks, aksi in (("Naik", self.naik), ("Muat ulang", self.muat),
                           ("Pilih folder...", self.pilih)):
            ttk.Button(baris, text=teks, command=aksi, takefocus=False).pack(side="left")
        self.lokasi = ttk.Label(kanan, wraplength=UKURAN[0])
        self.lokasi.pack(fill="x", pady=4)
        wadah = ttk.Frame(kanan)
        wadah.pack(fill="x")
        self.daftar = tk.Listbox(wadah, height=10, exportselection=False)
        gulir = ttk.Scrollbar(wadah, command=self.daftar.yview)
        self.daftar.config(yscrollcommand=gulir.set)
        self.daftar.pack(side="left", fill="x", expand=True)
        gulir.pack(side="left", fill="y")
        self.daftar.bind("<<ListboxSelect>>", self.lihat)
        self.daftar.bind("<Double-Button-1>", self.buka)
        self.daftar.bind("<Return>", self.buka)
        self.pratinjau = tk.Frame(kanan, width=UKURAN[0], height=UKURAN[1])
        self.pratinjau.pack(fill="both", expand=True, pady=(8, 0))
        self.pratinjau.pack_propagate(False)
        self.gambar = tk.Label(self.pratinjau)
        self.teks = tk.Text(self.pratinjau, wrap="word", state="disabled")
        root.bind("<space>", lambda e: self.foto())

        self.webcam = Webcam(NOMOR_KAMERA)
        self.tampilkan_teks("Pilih file untuk melihat isinya.")
        self.lokasi.config(text="Mencari folder Google Drive...")
        self.kerjakan("cari", cari_folder_drive, self.drive_ditemukan)
        self.perbarui()

    # -- kerja di belakang layar: file Drive bisa perlu diunduh dulu --
    def kerjakan(self, jenis, fungsi, selesai):
        nomor = self.tugas[jenis] = self.tugas.get(jenis, 0) + 1

        def jalan():
            try:
                hasil, salah = fungsi(), None
            except Exception as e:
                hasil, salah = None, e
            self.hasil.put((jenis, nomor, selesai, hasil, salah))
        threading.Thread(target=jalan, daemon=True).start()

    def perbarui(self):
        while not self.hasil.empty():
            jenis, nomor, selesai, hasil, salah = self.hasil.get()
            if nomor != self.tugas[jenis]:
                continue             # sudah ada permintaan yang lebih baru
            if salah:
                self.tampilkan_teks(f"Gagal: {salah}")
            else:
                selesai(hasil)
        frame = self.webcam.frame
        if frame is None:
            self.layar.config(image=self.kosong, text=self.webcam.status)
        else:
            im = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            self.foto_layar = ImageTk.PhotoImage(ImageOps.contain(im, UKURAN))
            self.layar.config(image=self.foto_layar, text="")
        self.root.after(33, self.perbarui)

    # -- webcam --
    def foto(self):
        frame = self.webcam.frame
        if frame is None:
            self.info.config(text="Webcam belum siap.")
            return
        if self.ke_drive.get() and not self.folder:
            self.info.config(text="Pilih folder Google Drive dulu.")
            return
        tujuan = self.folder if self.ke_drive.get() else FOLDER_FOTO
        try:
            hasil = simpan_foto(frame, tujuan)
        except OSError as e:
            messagebox.showerror("Foto gagal disimpan", str(e))
            return
        self.info.config(text=f"Tersimpan: {hasil}")
        if tujuan == self.folder:
            self.muat()

    # -- Google Drive --
    def drive_ditemukan(self, folder):
        if folder:
            self.akar = self.folder = folder
            self.muat()
        else:
            self.lokasi.config(text="Folder Google Drive tidak ditemukan otomatis. "
                                    "Pastikan Google Drive menyala, lalu klik 'Pilih folder...'.")

    def pilih(self):
        folder = filedialog.askdirectory(title="Pilih folder Google Drive")
        if folder:
            self.tugas["cari"] += 1  # abaikan pencarian otomatis
            self.akar = self.folder = Path(folder)
            self.muat()

    def naik(self):
        if self.folder and self.folder != self.akar:
            self.folder = self.folder.parent
            self.muat()

    def muat(self):
        if self.folder:
            folder = self.folder
            self.lokasi.config(text=str(folder))
            self.isi = []
            self.daftar.delete(0, "end")
            self.kerjakan("daftar", lambda: isi_folder(folder), self.isi_daftar)

    def isi_daftar(self, isi):
        self.isi = isi
        self.daftar.delete(0, "end")
        for path, folder in isi:
            self.daftar.insert("end", f"[Folder] {path.name}" if folder else path.name)

    def terpilih(self):
        pilihan = self.daftar.curselection()
        return self.isi[pilihan[0]] if pilihan and pilihan[0] < len(self.isi) else None

    def lihat(self, _=None):
        item = self.terpilih()
        if item and not item[1]:
            self.tampilkan_teks("Mengambil file dari Google Drive...")
            self.kerjakan("baca", lambda: baca_file(item[0]), self.tampilkan)

    def buka(self, _=None):
        item = self.terpilih()
        if not item:
            return
        if item[1]:
            self.folder = item[0]
            self.muat()
        else:
            try:
                buka_di_komputer(item[0])
            except OSError as e:
                messagebox.showerror("File gagal dibuka", str(e))

    def tampilkan(self, data):
        jenis, isi = data
        if jenis == "teks":
            self.tampilkan_teks(isi)
            return
        self.foto_drive = ImageTk.PhotoImage(isi)
        self.gambar.config(image=self.foto_drive)
        self.teks.pack_forget()
        self.gambar.pack(fill="both", expand=True)

    def tampilkan_teks(self, isi):
        self.teks.config(state="normal")
        self.teks.delete("1.0", "end")
        self.teks.insert("1.0", isi)
        self.teks.config(state="disabled")
        self.gambar.pack_forget()
        self.teks.pack(fill="both", expand=True)

    def tutup(self):
        self.webcam.tutup()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    Aplikasi(root)
    root.mainloop()
