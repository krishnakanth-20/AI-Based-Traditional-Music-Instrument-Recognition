"""Reviewed media manifest. Source credits are shown with each asset."""

from hashlib import md5
from urllib.parse import quote

SA3 = ("CC BY-SA 3.0", "https://creativecommons.org/licenses/by-sa/3.0/")
SA4 = ("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/")
BY3 = ("CC BY 3.0", "https://creativecommons.org/licenses/by/3.0/")
BY4 = ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/")
CC0 = ("CC0", "https://creativecommons.org/publicdomain/zero/1.0/")
PD = ("Public domain", None)


def credit(title, artist, license_info, source_url, changes):
    license_name, license_url = license_info
    return dict(title=title, artist=artist, license=license_name, license_url=license_url,
                source_url=source_url, changes=changes)


def commons(filename, artist, license_info, changes="Resized for display"):
    name = filename.replace(" ", "_")
    encoded = quote(name)
    digest = md5(name.encode("utf-8"), usedforsecurity=False).hexdigest()
    return (
        f"https://upload.wikimedia.org/wikipedia/commons/{digest[0]}/{digest[:2]}/{encoded}",
        credit(filename, artist, license_info, f"https://commons.wikimedia.org/wiki/File:{encoded}", changes),
    )


def image(filename, artist, license_info, width=960):
    original, attribution = commons(filename, artist, license_info)
    directory, encoded = original.rsplit("/", 1)
    thumb = directory.replace("upload.wikimedia.org", "thumb.wikimedia.org").replace(
        "/commons/", "/commons/thumb/"
    ) + f"/{encoded}/{width}px-{encoded}"
    return thumb, attribution


IMAGES = {
    "sitar": commons("Sitar3.jpg", "Sathyadeep", PD),
    "tabla": image("Tabla, musical instrument..JPG", "Naveed.yzi", SA4),
    "veena": commons("Saraswati-veena.jpg", "Rakshitaramesh1840260", SA4),
    "sarod": commons("Sarod 001.jpg", "Allauddin", SA3),
    "bansuri": commons("Bapu Padmanabha Venu Yatra.jpg", "Aantardhwani", SA4),
    "mridangam": image("Mannargudi Easwaran plays Mridangam.jpg", "Vijayanrajapuram", SA4),
    "harmonium": image("Harmonium A instrument of India.jpg", "Ishaan Gupta555505", SA4, 330),
    "tanpura": image("Male vocal Tanpura, Miraj 1963.JPG", "Martin spaink", SA3),
    "nadaswaram": image("Nadaswaram.jpg", "Bharath chandra badavath", SA4),
    "shehnai": commons("Shehnai.jpg", "Badagnani", BY3),
    "santoor": image("Indian santoor.jpg", "Mvkulkarni23; derivative image by Opus88888", SA3, 330),
    "violin": commons("Violin VL100.jpg", "Just plain Bill", PD),
}

EXCERPT = "First 12 seconds at most, converted to mono WAV"


def freesound(title, username, sound_id, uploader_id, changes=EXCERPT):
    return (
        f"https://cdn.freesound.org/previews/{sound_id // 1000}/{sound_id}_{uploader_id}-hq.mp3",
        credit(title, username, CC0, f"https://freesound.org/people/{username}/sounds/{sound_id}/", changes),
    )


def commons_mp3(filename, artist, license_info, changes):
    original, attribution = commons(filename, artist, license_info, changes)
    encoded = original.rsplit("/", 1)[-1]
    return original.replace("/commons/", "/commons/transcoded/") + f"/{encoded}.mp3", attribution


# Each entry identifies the download, credit, existing demo file and quiz eligibility.
SAMPLES = {
    "sitar": (*commons("Sitar clipping.ogg", "Sanath311", SA3, EXCERPT), "sitar.ogg", True),
    "tabla": (*freesound("TablaLoop 139bpm (processed tabla loop)", "MieliTietty", 536056, 10486071), "tabla-loop.mp3", True),
    "violin": (*commons("Violin open string.ogg", "Clngre", SA3, EXCERPT), "violin.ogg", True),
    "veena": (*commons("Veena-SARASWATHI-sounds-carnatic-music-TamilNadu.ogg", "தகவலுழவன்", SA3,
                       EXCERPT + ". The source includes background music."), None, False),
    "bansuri": (*freesound("Bansuri phrase in Rag Jog", "Ninad_P", 448458, 8324755), None, True),
    "mridangam": (*freesound("Mridangam-Khanda", "ajaysm", 176276, 2385996), None, True),
    "tanpura": (*freesound("Tanpura in E", "iluppai", 148850, 1558892), None, True),
    "sarod": (*freesound("Sarod loop", "bluedotproductions", 9608, 26516), None, True),
    "santoor": (*freesound("Indian santoor roll on D4", "batchku", 10666, 186), None, True),
    "harmonium": (*freesound("Harmonium Drone1", "easy_thunder", 264407, 4965426), None, True),
    "nadaswaram": (*commons_mp3("Thakil & Nadaswaram during temple Deeparadhana.ogg", "Vis M", BY4,
                               EXCERPT + ". Ensemble excerpt with thakil."), None, False),
}
