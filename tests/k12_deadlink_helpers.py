"""K12-NJ-DEADLINK-001: the Edison Twp contract URL changed after the base commits other tests compare against.
`undo` maps a current page/file back to its pre-ticket text so those comparisons stay exact; `FILES` are the committed files later scope tests exclude; `API_HISTORY_FILES` is the subset under api/, data/, or nj/history."""
OLD_URL = "https://5il" ".co/2u0cp"
NEW_URL = ("https://files-backend.assets.thrillshare.com/documents/asset/uploaded_file/4500/Eps/"
           "7025b86b-a5ce-4996-9ba2-429cad8337e7/ETEA-Certified-Contract-July-2023-June-2028.pdf")
WWP_OLD = "https://www.west-" "windsor-plainsboro.k12.nj.us/common/pages/DisplayFile.aspx?item" "Id=60107411"  # K12-UPKEEP-002
WWP_NEW = ("https://files-backend.assets.thrillshare.com/documents/asset/uploaded_file/6138/Wwps/f4577ad4-47f6-4cda-9f3a-8f09ca077dbe/"
           "2023-2027-WW-P-Education-Association-Contract.pdf")
FILES = ("api/v1/nj/3404500.json", "api/v1/nj/3417700.json", "nj/history/index.html",
         "nj/w-windsor-plainsboro-reg-3417700/index.html")
API_HISTORY_FILES = ("api/v1/nj/3404500.json", "api/v1/nj/3417700.json", "nj/history/index.html")
WWP_FILES = ("api/v1/nj/3417700.json", "nj/history/index.html", "nj/w-windsor-plainsboro-reg-3417700/index.html")


def _swap(text, new, old, old_short=None):
    raw = isinstance(text, bytes)
    s = text.decode("utf-8") if raw else text
    if old_short is None:
        old_short = old.rsplit("/", 1)[1]
    s = s.replace(new + '">' + new.rsplit("/", 1)[1] + "</a>", old + '">' + old_short + "</a>")
    s = s.replace(new, old)
    return s.encode("utf-8") if raw else s


def undo_wwp(text):
    return _swap(text, WWP_NEW, WWP_OLD, "DisplayFile.aspx")


def undo(text):
    return undo_wwp(_swap(text, NEW_URL, OLD_URL))
