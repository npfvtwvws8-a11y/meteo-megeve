
# -*- coding: utf-8 -*-
# METEO MEGEVE
# Auteur : Théophile Paget
# Version 12.0

# Compatibilité GitHub Pages : le workflow existant lance python meteo.py.
# Sur le serveur GitHub, les dépendances manquantes sont installées avant import.
# En exécution locale (Pyzo), comportement de la V12 inchangé.
import os
import sys
import subprocess
import importlib.util
from pathlib import Path
from datetime import datetime, timezone
from xml.sax.saxutils import escape
import re
import shutil

if __name__ == "__main__" and os.environ.get("GITHUB_ACTIONS") == "true":
    dependances = {
        "requests": "requests>=2.31,<3",
        "numpy": "numpy>=1.26,<3",
        "pandas": "pandas>=2.2,<3",
        "matplotlib": "matplotlib>=3.8,<4",
        "flask": "Flask>=3,<4"
    }
    manquantes = [
        paquet for module, paquet in dependances.items()
        if importlib.util.find_spec(module) is None
    ]
    if manquantes:
        subprocess.check_call([
            sys.executable, "-m", "pip", "install",
            "--disable-pip-version-check", *manquantes
        ])

import requests
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from flask import Flask, render_template_string, request
from concurrent.futures import ThreadPoolExecutor
from threading import Timer, Lock
from io import BytesIO
import base64
import webbrowser
import time

# ============================================================
# CONFIGURATION
# ============================================================

app = Flask(__name__)

DUREE = 240
FUSEAU = "Europe/Paris"
URL = "https://api.open-meteo.com/v1/forecast"

# Logo original du bulletin Météo Megève. Embarqué dans le fichier.
LOGO = "iVBORw0KGgoAAAANSUhEUgAAAbgAAAEECAIAAADVoLbqAAAACXBIWXMAAA7EAAAOxAGVKw4bAAAktUlEQVR4nO2diXsUVbrG7//iMMo4I3NdrjPjVUCYIISwJEAggixCQAICAgISFQRllVU2ibITtghEDFsQwmZYAgnZ95CQfSVrpzfu0b63b1NVXVVdXVVfVfX7e97HBztVp09VfeftOlXfOec/ngEAABDlP6grAAAARgdGCQAAEsAoAQBAAhglAABIAKMEAAAJYJQAACABjBIAACSAUQIAgAQwSgAAkABGCQAAEsAoAQBAAhglAABIAKMEAAAJYJQAACABjBIAACSAURqdXrv9/qPc5ran1BUBIHSBURqdu5nZ7L+FZRXdPT3UdQEgRIFRGpp7WTnef2fmFjidTsLKABCywCiNS0lFZY/N5vvJnYePqCoDQCgDozQobe0dtfWN/M9/e5Clf2UAUAu3y9nTXNpacqX27t7HV1aWnVtQdHJK/pExeYdGepR/JKrw5OTSc/PZX2vv7mktSe1uKnY77bTVhlEaEdbFzi4oFvyT2+2+/yhX5/oAECS2tsrG7JMVl+LzE6O9nihf+UfHlV9c1vDoeE9zGUn9YZRGRLyL3Wu35xSW6FYZABTj6G5tfHSiJDlOgTn6U/HpmQ2ZR+ydDXoeCIzScGTlF7LbRvFt2js7yyqf6FMfABTQ01JRfWsL60eraJHP6fDoqrR13Y2F+hwOjNJYPKmtYyYoc0skVwID0tNc+jh1hVb+yFPFpeXdDQVaHxSM0kB09/RUPKmWvz2SK4GhsHc1Pbm5Ke/QKN1c0qsn1zdq2hmHURqIh7n5ge6C5EpgEFpLrhQcm6C/RXqVnxjdnH/O7XZpcXQwSqNw52G20h2RXAkocdieVv66itAifVV+YYm9UyCvLkhglIagoLQ8mBtDJFcCKroa8ouSppH7o68Kjr/f8eS+uocJo6SnqaWlubUtmBKQXAlIaCu/7psrbiAdiWopTFHxSGGUxNgdjqLyx8GXg+RKoDONOUn0hiiq2rt7JTPtZAKjJCZDvTtBJFcC3ah/cIDcB+Wo+vY2VbwSRkmJgtfc4iC5UpCa+sZJ85cVq3HnDhiN2afIHTCA+8p7CcEfMoySjIqqas7kQKqA5EoOpY+r3h4z+YW3h74+PDqnUHgEPZBPS2EKufcFKubsQR41jJKGjo7O2gb1kxg8ILnSS3ZB0RsR45lLetTvvSjfKT5BoHRUZ+QdHk1ufArUVnYtmAOHURLgdrtzi7R98YLkSkb6g6x+QyK9LunRy4NHXb+TQV01U9LbUV9wLIbc8hTqSFR3s/JGB6Mk4P4jPW5qQjy58vKN230HjeC4pEcvDYy4mHaLuoImw+XsLUtZSO93Qaj4zCyXvVvZ4cMo9SansFitlAVxQjm58lTKpT79wwVd0iP219MXUqmraSbqMvaTO13wqr61Rdnhwyh1pba+saOzS7evC83kyoTEJBGL9NWhpGTqypqD7sZCkz6a5EvZoB0YpX702GyPn9To/KUhlVzJbqLX794n0yU92nEgkbrWRsftdpWem09ucGqp+PRMl7M30JMAo9SPrDydJhnlECLJlU6nc9m6LQG5pEdrdybo8zDEpLSW/krubuqqMftkoCcBRqkTD3JUzi0PCMsnV/ba7XHxqxW4pEfxG7a5XJpMz2V2XI6eolNTya1NXRUcm+C0dQR0HmCUelBSUUme2Gjh5MrOru5J85cpdkmPFqxc53BY8/wEQ3NeMrmvaaH6jP0BnQcYpea0tD1tMUbP15LJlezcjp4xL0iX9Ch26UpbL/GyqIbC7XIWJX1IbmpaqOBYTECpQjBKbWE3ccUVBhpibLHkypr6xrCJsaq4pEfszrSr28rPKALiafkNckfTTs0F5+SfChiltjwkfTTJx0rJld5B3OoqataCtvZ26oMzBOUXl5HbmXYqPjNL/ks8GKWGPMqnec0tjjWSKzmDuNVV+JTZjc0t1IdITG97LbmXaS35q93CKLWisqZWi8mBVMHsyZWCg7jV1eCY6dV19dQHSklT7mlyI9NadbJnYINRakJHV5d2kwOpgnmTK0UGcasr1q8vN/PPSZCUnV9MbmRaq/inGTLPBoxSfdxud15xKXUtpDFjcqXkIG519ebImIKScuqDJsDR02qZMYvi6m2XNVgORqk+qs9brh3mSq6UP4hbRb06bGxmXgH1oevN04pb5Bamj1oKL8g5ITBKlSkoKTPXeDhTJFcqGMStol4Ji0y3VlqVJHX3EsgtTB9V39oq54TAKNWkvqlZz8mB1MLgyZWKB3GrqL6DRqTeTKc+E/ph7cQgX5Wc/UjOCYFRqkav3V5ZrffkQKpg5OTKIAdxq6gXBwxPvnyV+nzoROHxieQWppMOj3Y5pLNTYJSqkV1g4oWrjJlcqcogbhXVp3944tkU6rOiOY7uFnr/0lG2NuncBhilOljgeb/RkitVHMStrhISk6jPjbZ0NxSQm5ee6qh5KHlOYJQqwPzFRO+ORTBOcqXqg7jV1eaEg9RnSEPaq+6Sm5eeai2+LHlOYJTB0tbeYZDJgVTBCMmVGg3iVlertu42V3qDfFqLL5Gbl55qyjsreU5glEHBbiRLKiqpa6EytMmVmg7iVldL1myyRk+CQ1PeGXLz0lMNmUclzwmMMiiyDDntRfBQJVfqMIhbXcXFr+61W20Ky8bsU+TmpafqHxyQPCcwSuXkFQX8mri2ofHb7w9MmLPYZgt4eSOd0T+5UrdB3Opq6qJ48ocV6gKj5AOjVEhNXUNAkwNlZOd+/OWaFwcM97SutTvlTltChc7JlToP4lZX4+MWt5twoIE/0PXmA6NUAruDqGtskrOlrdeedP7yyOlzOU2LmYLxM4p0S64kGcStrtgltsw7PbzM4QOjVEJ+SZnkNp5etsh7ibCJscbvgGudXEk7iFtdDZk0s76pWbtzpRtID+IDowwYyeW5Ob1sERm/A/5My+RKIwziVlcDo6dW1dRpca70BAnnfGCUgVFcUekve85fL1tEpuiAP9MmudI4g7jV1b9GTywuN9BycgrAEEY+MMoAaG5pFZwcSLKXLSJTdMCfqZ1cabRB3Orq9eHROYUmHvj/DJNi8IBRysXucFTW1HI+lN/LFpEpOuDP1EuuNOwgbhXV772oe1k5qpwuEjDNGgcYpVxyfbImFfSyRaRdB7yorCJiWty8FWsvpt1SZaWz4JMrDT6IW0W9PHjU9TsZwZ9zEjBxLwcYpSy8WTLB9LJFpEUH/Py1G38LG+39ilfCIoN3zCCTK00xiFtFvTQwgp1wxaeLECwFwQFGKU1ldY3T6VSlly0iFTvgLpdrwx6/OTdBOqbi5EoTDeJWUay7cPpCqoLTRQsWF+MAo5Sgo6Pz2M/n1epli7coVTrgT9s7pi6Kl/ONih1TQXKl6QZxq6tDSckBnS4jgOVqfYFRisF6mrFLV+jWnILvgBeVVQwcPy3Q71XgmAElV5p0ELe62nEgUelVpaEp9zS5kWmtuntyu3EwSjG+O3BU5+YUTAec81BSgQJyTJnJlaYexK36xTXRFJa97bXkRqa1uhvlzv4Fo/RL2p37+rdwZR1w8YeSCiTTMSWTKy0wiFtdxW/Yxi5WoNeXCmsnCRWfmSX/dwtGKUxVTd1r4eNI2lKgHXD5DyUVSNIx/SVXWmkQt7pasHKdw2GO6X6flt8gtzPt1FxwTv6pgFEKwEwhYtocwrYkvwOu7KGkAok4Jj+50nqDuNVV7NKVtl4TTPfrdjmLkj4kdzQtVHAsxmXvln8qYJQCfPrNt7QNSWYHPPiHkgrEd0xOcqVVB3Grq0nzl3V1m2C63+a8ZHJT00L1GfsDOg8wSi7Hks+Tt6IXpDrgqj+UVCBfx/QmV1p7ELe6ipq1oK29XcfQVoLL0VN0aiq5r6mrgmMTnLaOgM4DjPI5svIKXxoYQd6EPPLXAdf0oaQCeRzz7KVfH+bkW34Qt7oKnzK7sblF5yAPlNbSX8mtTV01Zp8M9CTAKP+fpta2tyInkTcerwQ74Lo9lIT00eCY6dV19SQBLxO321V6bj65u6ml4tMzXc6As5VhlP+L0+mcOG8pebPhiNMBJ3koCWmtt8dMLtdyGvng6W4stMyIxo4n9xWcARjl/8L6ueQNRlCeDrgRHkpC2unNkTEFJeXUjUCMuoz95B4XvKpvbVF2+DDK32F3auRNxZ9YB/z6nQxDPZSEtNCrw8Yaebp71l0tS1lI7nTBqPjMrIBSgnyBUT4rqagM5fkaIOPolbDIdN2XU5dPb0d9wbEYcr9TqCNR3c3KlxQNdaPs6OoKkXlkIVOo76ARqTfTqZuFXzqqM0z6sLKt7FowBx7SRul2u5EaDRlNLw4Ynnz5KnXj8EtLYQq56wWqxuxTQR51SBvl3sRT5K0Cgvjq0z888WwKdfvwC/Mdcu+Tr1rZc6mJELpG+VtGJqb/goyshMQk6lbil/oHB8gdUI6qb29TZWq7EDXKmvrGN4ZHk7cECBLX5oSD1G3FL405SeQ+KHEveXevWhOAhqJR9trtUTPnk7cBCJKjVVt3G3a637by6/lHxpAbooCORLUUqvnsIhSN8vON28mjH4Lka8maTeITJBPS1ZBflDSN3hl9VHD8fWXDb0QIOaM8lXKJPO4hKFDFxa9mPSHq1iOMw/a08tdV5P7oUfmFJfbORtWPMbSMMqew5OXBo8iDHoIUaOqieDmLFFHRWnKl4NgEQovMT4xuzj/ndmuy0kYIGWXr0/b+46aQhzsEKdb4uMXtnV3ULckv9q6mJzc35R0apb9LPrm+0d7ZoN2hhYpROp3OKQsxXBoyvUZOn9sie6FgEnqaSx+nrtDNIisuLe9u0HyMfKgY5eaEg+QhDkGqaMikmfVNzdRNSoKelorqW1vyj0RpZZGHR1elrZO/3myQhIRRXrmVTh7cEKSiBkZPraqpo25Y0ji6WxsfnShJjlPRIotPz2zIPKJpR5uP9Y2yoqq633tR5JENQerqX6MnFpc/pm5ecrG1VTZmn6y4FJ+fGK3AHPOPjiu/uKzh0fGe5jKS+lvcKLt7eoZN/og8piFIC70+PDqnsJi6kQWG2+XsaS5tLblSe3dv5ZWvys9/WvzTjILjMUx5f6wiy/7BPik7v5j9tfbuntaS1O6mYreTODXK4kY5f+Va8miGIO3Eekv3snKo25n1sbJR7jtxhjyOIUhrvTx41PU7GdStzeJY1ijvP8o1zsKzEKSpWKhfTLtF3easjDWNsqGp+Z+j3icPXwjSTX36h5++kErd8iyLBY3S7nBExy0iD1wI0l+HkpKp2581saBRrtq6mzxeIYhKOw4kUjdBC2I1o/w59Rp5pEIQrdbuTDDsFJYmxVJGWVhajsmBIIgpfsM2l0uTeXRCE+sYZXtH57sTPiQPUAgyiBasXOdwGHS6X9NhEaNkHY3YpSvIQxOCDKXYpSttvQad7tdcWMQovztwlDwoIciAmjR/WVe3caf7NQtWMMq0O/ex8CwE+VPUrAVt7e3UzdTcmN4oq2rqXgsfRx6LEGRkhU+Z3djcQt1YTYy5jbLHZouYNoc8CiHI+BocM726rp66yZoVcxvlp998Sx5/EGQWvT1mcnnlE+pWa0pMbJTHks+TRx4EmUtvjowpKCmnbrvmw6xGmZVXiMmBIEiBXh02NjNP89W4LIYpjbKpte2tyEnkAQdBJtUrYZHpD7Ko27GZMJ9ROp3OifOWkocaBJlafQeNSL2ZTt2aTYP5jHLtzgTyIIMgC+jFAcOTL1+lbtDmwGRGef7aDfLwgiDLqE//8MSzKdTN2gSYyShLKir7DYkkjy0IspgSEpOoG7fRMY1RdnR1hU2MJQ8pCLKkNiccpG7ihsYcRul2u+PiV5MHEwRZWKu27sZ0v/4wh1HuTTxFHkYQZHktWbPJ6cQUlgKYwCh/y8jE5EAQpI9Y163XjiksuRjdKGvqG98YHk0ePRAUOpq6KL67B1NYPoehjZL9skXNnE8eNxAUahoft7i9s4vaAAyEoY3y843bySMGgkJTI6fPbWl7Su0BRsG4Rnkq5RJ5rEBQKGvIpJn1Tc3UTmAIDGqUOYUlWHgWgsg1MHpqVU0dtR/QY0SjbH3a3n/cFPIQgSCI6V+jJxaXP6Z2BWIMZ5ROp3PKwnjy4IAgyKvXh0fnFBZTewMlhjPKzQkHycMCgiCO+r0XdS8rh9oeyDCWUV65lU4eEBAECerlwaOu38mgNgkaDGSUFVXV7FeLPBogCPKnlwZGXEy7RW0VBBjFKLt7eoZN/og8DiAIElef/uGnL6RSG4beGMUo569cSx4BEATJ1KGkZGrP0BVDGOW+E2fILzwEQQFpx4FEaufQD3qjvP8oFwvPQpAZtXZnQohMYUlslA1Nzf8c9T759YYgSJniN2xzuVy0NqIDlEZpdzii4xaRX2kIgoLRgpXrHA6LT/dLaZSrtu4mv8YQBAWv2KUrbb1Wnu6XzCh/Tr1GfnUhCFJLk+Yv6+q27HS/NEZZWFqOyYEgyGKKmrWgrb2dxFK0hsAo2zs6353wIflFhSBIdYVPmd3Y3KK/q2iN3kbpdrtjl64gv5wQBGmkwTHTq+vqdTYWrdHbKL87cJT8QkIQpKneHjO5vPKJzt6iKboaZdqd+1h4FoJCQW+OjCkoKdfTXjRFP6Osqql7LXwc+fWDIEgfvTpsbGZegW4Ooyk6GWWPzRYxbQ75lYMgSE+9EhaZ/iBLH5PRFJ2M8tNvviW/ZhAE6a++g0ak3kzXx2e0Qw+jPJZ8nvxqQRBEpRcHDE++fFUHq9EOzY0yK68QkwNBUIirT//wxLMpWruNdmhrlE2tbW9FTiK/SBAEGUEJiUmaGo52aGiUTqdz4ryl5NcGgiDjaHPCQe08Rzs0NMq1OxPIrwoEQUbTqq27TTfdr1ZGef7aDfLrAUGQMbVkzSbW49TIfLRAE6MsqajsNySS/GJAEGRYxcWv7rWbZgpL9Y2yo6srbGIs+WWAIMjgmroovrvHHFNYqmyUbreb/VCQXwAIgkyh8XGL2zu71HUhLVDZKPcmniI/9RAEmUgjp89taXuqrhGpjppG+VtGJiYHgiAoUA2ZNLO+qVlFL1Id1Yyypr7xjeHR5GccgiAzamD01KqaOrXsSHWI1/UGAADjA6MEAAAJYJQAACABjBIAACSAUQIAgAQwSgAAkABGCQAAEsAoAQBAAhglAABIAKMEAAAJYJQAACABjBIAACRQzSiPpd0MW/4VBEGQuZRwIRVGCUEQJCYYJQRBkIRglBAEQRKCUUIQBEkIRglBECQhGCUEQZCEYJQQBEES0tUoAQDAqsAoAQBAAhglAABIAKMEAAAJYJQAACABjBIAACSAUQIAgAShaJTZBUWvhY/z1bJ1W6grJY1Jqw1I+GLTDk60ZGTnUlfKxISiUcbFr37h7aFeRUyL6+ruoa6UNCatNiDBZusdPWOeb8DELl1BXSkTE3JGWVZZ9ad3hnmj55+j3q9taKSulDQmrTYgpKGp+a3ISb5eWVRWQV0psxJyRrl07WZv3Pxl0MhH+UXUNZKFSasNaMkrLv1b2Ghv5CxcvYG6RmYltIyyrrHppYER3rhJuXqDukayMGm1gRFIvZnu7Yu8OGB4TX0DdY1MSWgZ5dfffe+1mx0HEqmrIxeTVhsYhL2Jp7zx89XWXdTVMSUhZJRt7e2vhEV6wuWTr9ZTV0cuJq02MBRL1mzyhNBf/z2qpe0pdXXMRwgZZVNr2817Dzyy9dqpqyMXk1YbGAq7w3Hr/kNPFDW1tFJXx3yEkFECAIAyYJTg9959Wvq9UymX9hw5uXZnwpYfDh1KSj53JS0zr8DlclHXzoL02u0Z2bm/XEnbf/LMhj371u/68fujJ4//fCH94aPuHuTGGhFNjHLIpJm+2Vsc9ekf3tnVLVnIh4u/ECmEKf1BFmeXR/lF4rsEpIamZk+xKVdvqFisR+zotK62JGzLnQePjZn1Cbsi/kp7ddjYOV98w0xTC8e0WJxI0mOznb6QGhe/2vvQma8/DwiPmDZnb+Kp5tY2mcVqdzgfLV/F32D19u9lVozxy6/X+SW8FTnJ7XaTX46AIDBKplv3H0oW8lr4OIM0AOsZZXtn18bv9//136PkFzts8kfXfrsXSBRIY7E4EYH9zLAb9rciJ8ov9qWBEZ9v3N7e0SlZuHaHw34g+RsMjpkuWSUvi1Zv5Jfw9XfPWS2M0q+27z8qXkJZZZXkGYFRKguUB9l5/zVigrLC561Yq+ILJYvFiT8qqqqHT41TVvibI2Ou3r4rXr52h9PV3fPyYIFfU3ZE4lXywG4bBSONM1wCRulXUxbGi5fw0/lU4zQAKxnl+Ws3+g4aEUz50XGL2trbFcUFF4vFiSAPcvJfHx4dTPmsM3764hWRr9D0cOZ8/jV/m30nzohfF5GKDRw/jfByKIbGKP8+dIzvQwo+8Ru2GacBWMYof069pspXDJ08S5X5OCwWJ3xu3M34y6CRqnzLxbRb/r5F08MRDP5J85fJub7b9h3h77vx+/1UlyMYaIzyBanx+eFTZkuWAKMMKFBYL9V32C9fA8ZNnbb486VrN3/85Rp22yjewj9ZpcKoYYvFCYea+kbx56dvRU6c8snyRas3snMeu3Tlf0d9ILIxK6rezxdpejg9Nhv/WfZLAyM6urokry9n+iKPCkrKSS5HkJAZZeLZFH+7s7sVkfewChqAFsfoCwt3/pd+d0Di+ZoXHapts/WKeAprqzmFxZxdOru6WY+v/7gp/vY6ce5ikLWycJw4HM6xH33ir0qffLU+K6+Qv1fp46ovvv3uxQHDBfdiP2CC36X14cz94ht+4SJ3uB6aWtt857vyaMjEWP3rrwpkRskap7/df8vIlNwdRhkQuw4fF/yKV4eNvX0/U2TH7p4e34mLfPVKWOTT9o5gamXhONl34oy/E57+8JH4vsxDBe8u/zwgXHBKC60Ph3kiv/AlazaJ73X6gsDjY8G3czDK5/TeB7N8//fdCR/6233XoWO+W74zdrJgIguMUibsdlLw5WO/96L4N5J83G73Z+u3CtZw58FjwVTMqnFidzgEM4H+c+jYvOJSOSWwW0tmqfwSNu09wN9Yh/jhJ36+OTJG/PExu//lV6m88on+9VcF/YxyOe+5e5OflNoZS7703Wz+yrUGaQD+MLhRHvrpZ8Hyxd+l+sI6koI99zcixrNWpLhiVo2Tk79cEiz/zKVf5RfCrg6/hHGzF/K31CHs2bnlly8yKarT6eQbfcS0OMGNYZTPKfFsCicx5fKN3wR3f+P5dIpDSckGaQD+MLhRhk2M5Rf+/rwlARXyMDdf2G0vpCqumFXjZMSHc/mFT5y3NKBCmNf8azT3tvTlwaPYj5bOh8Ngl4Bf/tYfD/vb/l5WDn/7PUdOCm4Mo3xOp1IuRcct8v1k3a4f+PtWPKnh7JhTWGKQBuAPIxtlTX2DYOGSacx8xswSeDsRzOtvS8ZJ69N2wcIvXb8daFFVNXW5RSUckRilrdfe770oTvkjp8/1t/363fv49XlSWye4MYyS2wDW7/rR9xPBfgSnx/G3sNHsp9UIDUAEIxulYDeQ3aooGLt94txFwaIU182ScXL+mkAy2evDo/kGpxb6hD37ReR/hb9cHP6DmqhZC2jrHyS6GuWVW+m+n7Aelt3h4Oz7xaYdvtt4OixBNoDm1raAJGeArS8aGaUq1V6wch2/ZPZhQAfoobquXrCeZZVVCkp7ZtE44VTMI01XQNQn7DkXxSP2M8zfsq6xib/l/pN+B/NQNduA0NUo+b2Sh7n5nH0jps3x3cDzmi/IBhCoJsxZHNDxamSUqlQ7YprAKOMDp84GdIBeBN+eS6bU+cOScfLBgs+CCQYF6BP2vXb7fw7lvp/5aPkq/pbHfz7P2exP7wzzly2vW/2DRFejfMZ7sfDD8Z98d+zu6fnzgOdSiNPSf5+xxggNQAQjG6VgnsqNuxkBHaCXmI+X8EsTyQkXx5JxIvjLdPbSVWWnSA66hf3ir7/l7PJKWCQzUM5mM5et5GwWM/dTI9Q/GPQ2yqVrt/h+GBe/2nfHO5mPOHt5UpqN0ABEMLJR9n03gr+l4tVuZy9fzS9N8XpnlowTzlLaHkm+Opv8yWfhU2bLEevY6nk4vlz77R5/r5v3HvhuY3c4+EmXR8/8IlIsjFKgAbD/+n74j5ExvjvuPnzC96+sHM/nRmgAIhjWKDu6ugS3lDlNFh+Of3mkeGE/S8aJ4Lxk97JyxE8FPxPIn6pquO+OdQt7ZoL87MhVW3f7bnPr/kPOBuzeX3wSYhilQAMor3wicuE5N+3L1m3xfG6EBiCCYY2SRbbgluIzTYjw6TfcztcL2hileeNEcERN2p374qfCFEb57PdfSu54Vs60aau3f8/ZgLUO8TJhlAINgPFGxHjfz30f37w5MkZwlyAbwGvh4wJSoO8oNTJKVar996Fj+CVL3uD4I3Yp9/ET067Dx5WVZsk4GRwznV9y8uWr/C190cIotQj763cy+F/km/bw7/dn+Lug/qBqtgFBYJSc24EvNu3wfF5ZXevvAhghP04EI+dRDpog0G5Trt5QVppgzrlgjogcLBkn42Yv5Je8+/AJ8b20MEpVDoeDw+Hkz0PsfdXGvzR9342QzNpBHqVwA9ibeMr3c+8IUPar6/s5ux7eAo3QAEQwslGy/gi/5PW7flRQFGskgg/gJPuV/rBknAhOCc7uxMX3MotRMvgzpHiHwx5MSg70wPWvvzIIjPJBdp7v597F9lZs3un7+YwlX3oLNEIDEMHIRrlhj8BgMvF0DX/kFBbzi2KXT/Fka5aMkx9PnOaXzNzc6RQbmVNU/pg/WjErr5A/4Sa5UfJf17w4YHh75+/z+E5dFM/5k+QzB/3rrwwCo+y12zmzHngW2xs142PfD32ffBmhAYhgZKO8fV9g0sY/DwjnZ5lIsmZHAr+oyNj5iutmyTgpKCkXLFzBWG9mlPxyyI2SOT7n8fELfzzM6bHZOLPis/6HnCVDYJTCDeAZ7znO9v1HbbZezsTOdzOzvdsboQGIYGSjtPXaBRd1CDT5kZUjuEiW4AyJMrFknLjdbr6PMMV8HNh0TYwfjiUZ0CgZn2/czvmuxV9/e/X2Xc6Hc774Rk5pMEq/DWDdrh98/zRlYTxnXibWGNgPlHd7IzQAEYxslM/8PDX7+9AxAa0usuWHQ4KVZD1ExRWzapx8KTTcm+nclTT5hTxt7xAcMGoEo2SnlPNd7LeB754yx7bCKP02gNSbzw2wZ412z5GTvp+MnjHPt0CDNAB/GNwoswuEy5/12Vfik1R7ySkseWmgwAgfyRQ5cawaJ8zLOCMsPWK35P6mGuMjmLJqEKN0uVycDC0mTsel35BImUvAwyj9NoCWtqecv3LSrzjp/gZpAP4wuFEyJs1fJvgVn63fKumVBSXl/lamllz+RRwLx4nglOBMb4+ZzHc6DuyK+LsnNYhRPvMzSZKv5E9UCqP02wCeCSWm+uqXX6/7bmycBiCI8Y0yIzuXvySeRx8s+OxxdY3gXqzFHvrpZ3ZrILhjoHOk87FwnJRXPhGszAt/rC8mknlaXP44Zu6nIodsEKO8m5ktbpTyZ4aGUYo1AH9r+3lU29Dou7HOQ9M8Yl8q83gNMoRRvNqbEw7626XvoBGzl68+dyUtv6SsubWtsrqWNYMtPxwSHGTiEbvH5FwjBVg7TvytnONR2MTY7fuPsvPMjK+ptS2nsCTp/OVpiz8X7LP7SrshjOKHw4H9iIrkfrIfA/4Uov6garYBQWaUImH031EfcAo0VAPgYwqjdLlc7B5QrW/xTGsWJJaPE38dcPkaMG4q5xODGCVj5ZZd/grxjr6XA4xSrAGUVVb5O1T+Qu9GawAcTGGUz/5Yk54z360CsS684nl/OVg+Tmy99o+Wr1Jc8t+Hjil9XPXO2Mm+HxrHKDOyc/0V4sl4lQmMUqwBPOOtoucVvx0arQFwMItRMjq7uln/TnHhrJN+4dpNmcclSSjECbuR97cqurhYH9wz1eOsz77y/dw4Rsl634KTb/7XiAniw5AMUv+AoDRKwalomLILuNPKGrAB+GIio3z2x8iKzQkHBUdti4vdjWbmFcg8KDmETpycvpD6D14+jYjYxt6bsm37jvj+yThGyVi9bQ+/hC//b/oSmcAoJRoAJyfOe5z89eoM2wA8mMsoPdQ3NbM7Hc4oF38aGD01+fJVmUmX8gmpOGH38ut2/cBfdoajP70zjN1CNvnMdMtJJjWUUT7IEVjt/f6jXPkl0NZfPpoYJTALHV1dl67fZo753gezWA/Xm0L0l0Ej3x4zOebjJbsPn8gvKaOupnWwOxzX72SwEx4xLc470rFP//B/jno/auZ8drZr6rm5BOz3oKGp2auAerVALWCU4P9xuVzNrW1yJjIAqsB8k51wBWusA52BUQIAgAQwSgAAkABGCQAAEsAoAQBAAhglAABIAKMEAAAJYJQAACABjBIAACSAUQIAgAQwSgAAkABGCQAAEsAoAQBAAhglAABIAKMEAAAJYJQAACABjBIAACSAUQIAgAQwSgAAkABGCQAAEsAoAQBAAhglAABIAKMEAAAJ/gd7HOHUgGJZ+gAAAABJRU5ErkJggg=="

SITES = {
    1100: {
        "nom": "Megève",
        "lat": 45.85675,
        "lon": 6.61810,
        "couleur": "#b52d25"
    },
    2000: {
        "nom": "Côte 2000",
        "lat": 45.81000,
        "lon": 6.64500,
        "couleur": "#2459a6"
    }
}

MODELES = {
    "ICON CH1": ("meteoswiss_icon_ch1", 30, 2),
    "ICON CH2": ("meteoswiss_icon_ch2", 30, 5),
    "AROME": ("meteofrance_arome_france_hd", 35, 2),
    "ARPEGE": ("meteofrance_arpege_europe", 15, 4),
    "ECMWF": ("ecmwf_ifs025", 30, 11),
    "ICON EU": ("icon_eu", 15, 5),
    "GFS": ("gfs_global", 15, 11),
    "GEM": ("gem_global", 10, 10),
    "UKMO": ("ukmo_global_deterministic_10km", 15, 7)
}

VARIABLES = [
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "snowfall",
    "wind_speed_10m",
    "wind_gusts_10m",
    "wind_direction_10m",
    "cloud_cover",
    "pressure_msl",
    "freezing_level_height",
    "is_day"
]

JOURS = [
    "Lundi", "Mardi", "Mercredi", "Jeudi",
    "Vendredi", "Samedi", "Dimanche"
]

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "font.size": 10,
    "text.color": "black",
    "axes.labelcolor": "black",
    "axes.titlecolor": "black"
})

# ============================================================
# OUTILS MATHEMATIQUES
# ============================================================

def valides(a):
    a = np.asarray(a, dtype=float)
    return a[np.isfinite(a)]


def moyenne(a):
    a = valides(a)
    return np.mean(a) if len(a) else np.nan


def minimum(a):
    a = valides(a)
    return np.min(a) if len(a) else np.nan


def maximum(a):
    a = valides(a)
    return np.max(a) if len(a) else np.nan


def somme(a):
    a = np.asarray(a, dtype=float)

    if not len(a) or not np.isfinite(a).all():
        return np.nan

    return np.sum(a)


def nombre(x, precision=0):
    if not np.isfinite(x):
        return "ND"

    return f"{x:.{precision}f}"


def jour(d):
    return JOURS[d.weekday()].lower()


def date_texte(d):
    return jour(d) + " " + d.strftime("%d/%m")


# ============================================================
# TEMPERATURE HUMIDE ET NEIGE
# ============================================================

def temperature_humide(T, R):

    R = np.clip(R, 5, 100)

    Th = (
        T * np.arctan(0.151977 * np.sqrt(R + 8.313659))
        + np.arctan(T + R)
        - np.arctan(R - 1.676331)
        + 0.00391838 * R**1.5
        * np.arctan(0.023101 * R)
        - 4.686035
    )

    return Th.where(T.between(-20, 50))


def calcul_neige(h):

    T = h["temperature_2m"]
    R = h["relative_humidity_2m"]
    V = h["wind_speed_10m"]
    P = h["precipitation"]

    Th = temperature_humide(T, R)

    fraction = 1 / (
        1 + np.exp(np.clip(3.5 * (Th - 0.5), -60, 60))
    )

    densite = np.clip(
        70 + 4 * np.maximum(T + 10, 0) + 0.5 * V,
        50, 220
    )

    neige_physique = 100 * P * fraction / densite
    neige_modele = h["snowfall"]

    neige = 0.65 * neige_modele + 0.35 * neige_physique

    neige = neige.combine_first(neige_modele)
    neige = neige.combine_first(neige_physique)

    h["temperature_humide"] = Th
    h["fraction_neige"] = fraction
    h["neige"] = neige.clip(lower=0)

    return h


# ============================================================
# ACQUISITION DES MODELES
# ============================================================

def acquisition(nom, dates):

    identifiant, coefficient, horizon = MODELES[nom]

    parametres = {
        "latitude": ",".join(
            str(s["lat"]) for s in SITES.values()
        ),
        "longitude": ",".join(
            str(s["lon"]) for s in SITES.values()
        ),
        "elevation": ",".join(map(str, SITES)),
        "models": identifiant,
        "forecast_days": horizon,
        "timezone": "GMT",
        "wind_speed_unit": "kmh"
    }

    groupes = [
        VARIABLES,

        [
            v for v in VARIABLES
            if v != "freezing_level_height"
        ],

        [
            v for v in VARIABLES
            if v not in [
                "freezing_level_height",
                "pressure_msl",
                "is_day"
            ]
        ],

        [
            "temperature_2m",
            "relative_humidity_2m",
            "precipitation",
            "snowfall",
            "wind_speed_10m",
            "wind_direction_10m",
            "cloud_cover"
        ],

        [
            "temperature_2m",
            "relative_humidity_2m",
            "precipitation",
            "wind_speed_10m",
            "cloud_cover"
        ]
    ]

    try:

        for groupe in groupes:

            r = requests.get(
                URL,
                params=dict(
                    parametres,
                    hourly=",".join(groupe)
                ),
                timeout=15
            )

            if r.status_code != 400:
                break

        r.raise_for_status()

        js = r.json()

        if isinstance(js, dict):
            js = [js]

        if len(js) != len(SITES):
            raise ValueError("Nombre de sites incorrect")

        resultat = {}

        for z, site in zip(SITES, js):

            h = pd.DataFrame(site["hourly"])

            h.index = pd.to_datetime(
                h.pop("time"), utc=True
            )

            h = h.reindex(
                index=dates,
                columns=VARIABLES
            )

            h = h.apply(
                pd.to_numeric,
                errors="coerce"
            )

            for v in [
                "precipitation",
                "snowfall",
                "wind_speed_10m",
                "wind_gusts_10m"
            ]:
                h[v] = h[v].clip(lower=0)

            for v in [
                "relative_humidity_2m",
                "cloud_cover"
            ]:
                h[v] = h[v].clip(0, 100)

            resultat[z] = calcul_neige(h)

        if not any(
            h["temperature_2m"].notna().any()
            for h in resultat.values()
        ):
            raise ValueError("Données indisponibles")

        print(nom, ": OK")

        return nom, resultat, None

    except Exception as e:

        print(nom, ": indisponible")

        return nom, None, str(e)


# ============================================================
# PONDERATION SELON L'ECHEANCE
# ============================================================

def poids(nom, variable):

    t = np.arange(DUREE)

    w = np.full(
        DUREE,
        float(MODELES[nom][1])
    )

    if nom in ["AROME", "ICON CH1"]:

        w *= np.select(
            [t < 12, t < 24, t < 36],
            [2.0, 1.7, 1.3],
            default=0.8
        )

    if nom == "ICON CH2":
        w[t < 48] *= 1.5

    if nom == "ECMWF":
        w[t >= 48] *= 1.5
        w[t >= 120] *= 1.3

    if nom in ["GFS", "GEM", "UKMO"]:
        w[t >= 72] *= 1.3
        w[t >= 120] *= 1.2

    if variable in ["precipitation", "neige"]:

        if nom in ["AROME", "ICON CH1", "ICON CH2"]:
            w[t < 36] *= 1.3

    return w


# ============================================================
# FUSION MULTI-MODELES
# ============================================================

def fusion(D, z, variable):

    A = np.array([
        d[z][variable].to_numpy(dtype=float)
        for d in D.values()
    ])

    W = np.array([
        poids(nom, variable)
        for nom in D
    ])

    ok = np.isfinite(A)
    den = np.sum(W * ok, axis=0)

    if variable == "wind_direction_10m":

        rad = np.deg2rad(np.where(ok, A, 0))

        X = np.sum(W * ok * np.cos(rad), axis=0)
        Y = np.sum(W * ok * np.sin(rad), axis=0)

        m = np.rad2deg(np.arctan2(Y, X)) % 360

        m[den == 0] = np.nan
        m[np.hypot(X, Y) < 0.1 * den] = np.nan

    else:

        num = np.sum(
            W * np.where(ok, A, 0),
            axis=0
        )

        m = np.divide(
            num,
            den,
            out=np.full(DUREE, np.nan),
            where=den > 0
        )

    bas = np.full(DUREE, np.nan)
    haut = np.full(DUREE, np.nan)

    if variable != "wind_direction_10m":

        for i in range(DUREE):

            valeurs = A[ok[:, i], i]

            if len(valeurs) >= 3:

                bas[i], haut[i] = np.percentile(
                    valeurs, [10, 90]
                )

    return {
        "m": m,
        "bas": bas,
        "haut": haut,
        "n": ok.sum(axis=0)
    }


# ============================================================
# PROBABILITE DE PRECIPITATIONS
# Utilisee uniquement dans les calculs
# ============================================================

def probabilites(z, dates):

    s = SITES[z]

    try:

        r = requests.get(
            URL,
            params={
                "latitude": s["lat"],
                "longitude": s["lon"],
                "elevation": z,
                "hourly": "precipitation_probability",
                "forecast_days": 11,
                "timezone": "GMT"
            },
            timeout=15
        )

        r.raise_for_status()

        h = pd.DataFrame(r.json()["hourly"])

        h.index = pd.to_datetime(
            h.pop("time"), utc=True
        )

        return (
            pd.to_numeric(
                h["precipitation_probability"],
                errors="coerce"
            )
            .reindex(dates)
            .clip(0, 100)
            .to_numpy()
        )

    except Exception:

        return np.full(DUREE, np.nan)


# ============================================================
# MOTEUR METEOROLOGIQUE
# ============================================================

def calcul():

    maintenant = pd.Timestamp.now(tz="UTC")

    dates = pd.date_range(
        maintenant.floor("h") + pd.Timedelta(hours=1),
        periods=DUREE,
        freq="h"
    )

    print("Récupération des modèles...")

    with ThreadPoolExecutor(max_workers=6) as ex:

        taches = [
            ex.submit(acquisition, nom, dates)
            for nom in MODELES
        ]

        taches_proba = {
            z: ex.submit(probabilites, z, dates)
            for z in SITES
        }

        resultats = [t.result() for t in taches]

        proba = {
            z: t.result()
            for z, t in taches_proba.items()
        }

    D = {
        nom: d
        for nom, d, e in resultats
        if d is not None
    }

    erreurs = {
        nom: e
        for nom, d, e in resultats
        if e is not None
    }

    if not D:
        raise RuntimeError("Aucun modèle disponible.")

    variables = VARIABLES + [
        "neige",
        "temperature_humide",
        "fraction_neige"
    ]

    P = {
        z: {
            v: fusion(D, z, v)
            for v in variables
        }
        for z in SITES
    }

    T1 = P[1100]["temperature_humide"]["m"]
    T2 = P[2000]["temperature_humide"]["m"]

    gradient = (T1 - T2) / 900

    L = 1100 + np.divide(
        T1 - 0.5,
        gradient,
        out=np.full(DUREE, np.nan),
        where=gradient > 0.003
    )

    L[(L < 800) | (L > 2300)] = np.nan

    limites = {
        z: np.where(proba[z] > 90, L, np.nan)
        for z in SITES
    }

    return {
        "dates": dates.tz_convert(FUSEAU),
        "dates_utc": dates,
        "P": P,
        "D": D,
        "L": limites,
        "proba": proba,
        "modeles": list(D),
        "erreurs": erreurs,
        "heure": maintenant.tz_convert(FUSEAU)
    }


# ============================================================
# DESCRIPTION QUALITATIVE DES QUANTITES DE NEIGE
# ============================================================

def quantite_neige(n, lointain=False):

    if not np.isfinite(n):
        return "des quantités encore difficiles à évaluer"

    if n < 0.5:
        return "aucune chute significative"

    if n < 2:
        return "un léger saupoudrage"

    if n < 5:
        return "quelques centimètres"

    if n < 10:
        return "de l'ordre de 5 à 10 cm"

    if n < 20:
        return "une dizaine à une vingtaine de centimètres"

    if n < 30:
        return "de l'ordre de 20 à 30 cm"

    if n < 50:
        return "plusieurs dizaines de centimètres"

    if lointain:
        return "des quantités potentiellement importantes"

    if n < 80:
        return "de l'ordre d'un demi-mètre ou davantage"

    return "des quantités de neige potentiellement très importantes"


# ============================================================
# ANALYSE DES EPISODES DE PRECIPITATIONS
# ============================================================

def episodes(data, z):

    R = data["P"][z]["precipitation"]["m"]
    N = data["P"][z]["neige"]["m"]

    actifs = np.isfinite(R) & (R >= 0.15)

    indices = np.flatnonzero(actifs)

    if not len(indices):
        return []

    groupes = np.split(
        indices,
        np.where(np.diff(indices) > 5)[0] + 1
    )

    resultat = []

    for groupe in groupes:

        a = int(groupe[0])
        b = int(groupe[-1]) + 1

        pluie = somme(R[a:b])
        neige = somme(N[a:b])

        if not np.isfinite(pluie) or pluie < 1:
            continue

        scenarios = []

        for d in data["D"].values():

            n = somme(
                d[z]["neige"].to_numpy()[a:b]
            )

            if np.isfinite(n):
                scenarios.append(n)

        accord = np.nan

        if len(scenarios) >= 3:

            accord = np.mean(
                np.array(scenarios) >= 1
            )

        resultat.append({
            "debut": a,
            "fin": b,
            "pluie": pluie,
            "neige": neige,
            "accord": accord,
            "scenarios": scenarios
        })

    return resultat


# ============================================================
# ANALYSE DE LA TENDANCE THERMIQUE
# ============================================================

def tendance_thermique(T, a, b):

    valeurs = T[a:b]

    if np.isfinite(valeurs).mean() < 0.8:
        return "L'évolution des températures reste mal définie."

    milieu = len(valeurs) // 2

    t1 = moyenne(valeurs[:milieu])
    t2 = moyenne(valeurs[milieu:])

    delta = t2 - t1

    if delta >= 5:
        return "Redoux assez marqué au fil de la période."

    if delta >= 2:
        return "Les températures devraient progressivement remonter."

    if delta <= -5:
        return "Refroidissement marqué au cours de la période."

    if delta <= -2:
        return "Tendance à un refroidissement progressif."

    return "Peu d'évolution thermique notable en moyenne."


# ============================================================
# DESCRIPTION DU CIEL
# ============================================================

def description_ciel(c):

    if not np.isfinite(c):
        return "Nébulosité difficile à préciser."

    if c < 20:
        return "Temps largement ensoleillé."

    if c < 45:
        return "De belles éclaircies malgré quelques passages nuageux."

    if c < 70:
        return "Alternance de nuages et d'éclaircies."

    if c < 90:
        return "Ciel généralement très nuageux."

    return "Ciel le plus souvent couvert."


# ============================================================
# DIRECTION DU FLUX
# ============================================================

def direction_dominante(D):

    D = valides(D)

    if not len(D):
        return None

    rad = np.deg2rad(D)

    x = np.mean(np.cos(rad))
    y = np.mean(np.sin(rad))

    if np.hypot(x, y) < 0.3:
        return None

    angle = np.rad2deg(np.arctan2(y, x)) % 360

    noms = [
        "nord", "nord-est", "est", "sud-est",
        "sud", "sud-ouest", "ouest", "nord-ouest"
    ]

    return noms[int((angle + 22.5) // 45) % 8]


# ============================================================
# EVALUATION DE L'ACCORD DES MODELES
# ============================================================

def accord_modeles(data, z, a, b):

    P = data["P"][z]["temperature_2m"]

    dispersion = moyenne(
        P["haut"][a:b] - P["bas"][a:b]
    )

    nombre = minimum(P["n"][a:b])

    if not np.isfinite(nombre) or nombre < 3:
        return "Comparaison limitée par le nombre de modèles."

    if not np.isfinite(dispersion):
        return "Dispersion difficile à évaluer."

    if dispersion < 2:
        return "Scénarios thermiques assez proches."

    if dispersion < 4:
        return "Quelques divergences entre les modèles."

    return "Divergences importantes entre les scénarios."


# ============================================================
# BULLETIN METEOROLOGIQUE - VERSION 12
# ============================================================

def bulletin_general(data, z):

    P = data["P"][z]
    dates = data["dates"]

    T = P["temperature_2m"]["m"]
    C = P["cloud_cover"]["m"]
    R = P["precipitation"]["m"]
    N = P["neige"]["m"]
    V = P["wind_gusts_10m"]["m"]
    D = P["wind_direction_10m"]["m"]

    bulletin = []

    # --------------------------------------------------------
    # SITUATION GENERALE
    # --------------------------------------------------------

    r48 = somme(R[:48])
    n48 = somme(N[:48])

    flux = direction_dominante(D[:48])

    if not np.isfinite(r48):

        texte = (
            "La situation météorologique à court terme "
            "reste difficile à préciser."
        )

    elif r48 < 1:

        texte = (
            "Temps globalement calme et sec "
            "sur le massif pour les prochaines 48 heures."
        )

    elif r48 < 5:

        texte = (
            "Conditions assez changeantes, "
            "avec quelques passages perturbés."
        )

    else:

        texte = (
            "Une séquence de temps perturbé "
            "devrait concerner le massif."
        )

    if flux:
        texte += f" Vent dominant de secteur {flux}."

    if np.isfinite(n48) and n48 >= 2:
        texte += " Ambiance à caractère hivernal."

    bulletin.append({
        "titre": "Situation générale",
        "texte": texte
    })

    # --------------------------------------------------------
    # PROCHAINES 48 HEURES
    # --------------------------------------------------------

    textes = []

    for a, b in [(0, 24), (24, 48)]:

        c = moyenne(C[a:b])
        r = somme(R[a:b])
        n = somme(N[a:b])

        titre = (
            "Dans les prochaines 24 heures"
            if a == 0
            else "Entre 24 et 48 heures"
        )

        if not np.isfinite(r):

            description = (
                "conditions encore mal renseignées."
            )

        elif r < 0.5:

            description = description_ciel(c)

        elif np.isfinite(n) and n >= 1:

            description = (
                "passages neigeux possibles, "
                "avec " + quantite_neige(n) + "."
            )

        elif r >= 3:

            description = (
                "temps perturbé avec des précipitations."
            )

        else:

            description = (
                "quelques faibles précipitations possibles."
            )

        textes.append(titre + " : " + description)

    textes.append(tendance_thermique(T, 0, 48))

    rafale = maximum(V[:48])

    if np.isfinite(rafale):

        if rafale >= 70:
            textes.append("Vent potentiellement fort en rafales.")

        elif rafale >= 40:
            textes.append("Vent parfois soutenu.")

        else:
            textes.append("Vent généralement faible à modéré.")

    limites = valides(data["L"][z][:48])

    if len(limites):

        altitude = int(
            round(np.median(limites) / 200) * 200
        )

        textes.append(
            f"Limite pluie-neige vers {altitude} m "
            "lors des précipitations les plus probables."
        )

    bulletin.append({
        "titre": "Prévisions à court terme",
        "texte": " ".join(textes)
    })

    # --------------------------------------------------------
    # EVOLUTION DE J+2 A J+5
    # --------------------------------------------------------

    textes = []

    r = somme(R[48:120])
    n = somme(N[48:120])
    c = moyenne(C[48:120])

    if not np.isfinite(r):

        textes.append(
            "L'évolution à moyen terme reste "
            "partiellement indéterminée."
        )

    elif r < 1:

        textes.append(
            "Une période globalement sèche "
            "semble se dessiner."
        )

        textes.append(description_ciel(c))

    elif r < 5:

        textes.append(
            "Quelques passages perturbés "
            "pourraient circuler sur le massif."
        )

    else:

        textes.append(
            "Le temps pourrait devenir ou rester "
            "sensiblement perturbé."
        )

    textes.append(tendance_thermique(T, 48, 120))

    if np.isfinite(n):

        if n >= 1:

            textes.append(
                "Les chutes de neige pourraient apporter "
                + quantite_neige(n)
                + " sur cette période, à confirmer."
            )

        else:

            textes.append(
                "Pas de signal neigeux marqué à ce stade."
            )

    bulletin.append({
        "titre": (
            "Évolution du "
            + date_texte(dates[48])
            + " au "
            + date_texte(dates[119])
        ),
        "texte": " ".join(textes)
    })

    # --------------------------------------------------------
    # TENDANCE DE J+5 A J+10
    # --------------------------------------------------------

    textes = []

    r = somme(R[120:240])
    n = somme(N[120:240])

    if not np.isfinite(r):

        textes.append(
            "Les données disponibles ne permettent pas "
            "de dégager une tendance complète."
        )

    elif r < 2:

        textes.append(
            "Une évolution vers des conditions "
            "plus stables est envisageable."
        )

    elif r < 10:

        textes.append(
            "Des passages perturbés restent possibles, "
            "entrecoupés de périodes plus calmes."
        )

    else:

        textes.append(
            "Plusieurs perturbations pourraient "
            "concerner le massif en seconde partie de période."
        )

    textes.append(tendance_thermique(T, 120, 240))

    if np.isfinite(n):

        if n >= 20:

            textes.append(
                "Le signal neigeux mérite d'être surveillé : "
                "un ou plusieurs épisodes conséquents "
                "sont envisageables."
            )

        elif n >= 5:

            textes.append(
                "Des possibilités de chutes de neige "
                "se dessinent, sans pouvoir encore "
                "préciser les quantités."
            )

        elif n >= 1:

            textes.append(
                "Quelques faibles chutes de neige "
                "ne sont pas exclues."
            )

        else:

            textes.append(
                "Aucun signal neigeux important "
                "ne ressort actuellement de la fusion."
            )

    textes.append(
        "Chronologie et intensité restent très incertaines."
    )

    bulletin.append({
        "titre": (
            "Tendance jusqu'au "
            + date_texte(dates[-1])
        ),
        "texte": " ".join(textes)
    })

    # --------------------------------------------------------
    # PRINCIPAL EPISODE NEIGEUX
    # --------------------------------------------------------

    E = [
        e for e in episodes(data, z)
        if np.isfinite(e["neige"])
        and e["neige"] >= 2
    ]

    if E:

        principal = max(
            E,
            key=lambda e: e["neige"]
        )

        a = principal["debut"]
        b = principal["fin"]

        debut = dates[a] - pd.Timedelta(hours=1)
        fin = dates[b - 1]

        texte = (
            "La période à surveiller se situe "
            "entre le " + date_texte(debut)
            + " et le " + date_texte(fin) + ". "
        )

        if b <= 120:

            texte += (
                "Le scénario central suggère "
                + quantite_neige(principal["neige"])
                + " de neige fraîche."
            )

        else:

            texte += (
                "Un épisode neigeux pourrait se dessiner, "
                "mais il est encore trop tôt pour avancer "
                "une quantité fiable."
            )

        accord = principal["accord"]

        if np.isfinite(accord):

            if accord < 0.5:

                texte += (
                    " Les modèles divergent fortement "
                    "sur la présence de neige."
                )

            elif accord < 0.8:

                texte += (
                    " Le caractère neigeux de cet épisode "
                    "reste discuté entre les modèles."
                )

            else:

                texte += (
                    " Plusieurs scénarios convergent "
                    "vers un épisode neigeux."
                )

        bulletin.append({
            "titre": "Neige : période à surveiller",
            "texte": texte
        })

    # --------------------------------------------------------
    # INCERTITUDES
    # --------------------------------------------------------

    texte = (
        "Court terme : "
        + accord_modeles(data, z, 0, 48)
        + " Moyen terme : "
        + accord_modeles(data, z, 48, 120)
        + " Au-delà de cinq jours, les prévisions "
        "doivent être considérées comme une tendance."
    )

    bulletin.append({
        "titre": "Accord des modèles",
        "texte": texte
    })

    return bulletin


# ============================================================
# DETERMINATION DU TEMPS
# ============================================================

def type_temps(P, z, idx):

    n = moyenne(P[z]["neige"]["m"][idx])
    p = moyenne(P[z]["precipitation"]["m"][idx])
    c = moyenne(P[z]["cloud_cover"]["m"][idx])
    f = moyenne(P[z]["fraction_neige"]["m"][idx])

    if np.isfinite(n) and n >= 0.1:

        if np.isfinite(f) and f < 0.8:
            return "Mixte"

        return "Neige"

    if np.isfinite(p) and p >= 0.1:

        if not np.isfinite(n):
            return "Inconnu"

        return "Pluie"

    if not np.isfinite(p) or not np.isfinite(c):
        return "Inconnu"

    if c < 25:
        return "Soleil"

    if c < 70:
        return "Éclaircies"

    return "Nuageux"


# ============================================================
# PICTOGRAMMES
# ============================================================

def pictogramme(meteo, journee=1):

    soleil = """
    <g stroke="#c49b00" stroke-width="1.5">
    <circle cx="13" cy="12" r="6" fill="#ffdb39"/>
    <path d="M13 1V4 M13 20V23 M2 12H5 M21 12H24
    M5 4L7 6 M19 18L21 20 M5 20L7 18 M19 6L21 4"/>
    </g>
    """

    lune = """
    <path d="M17 3 A10 10 0 1 0 24 17
    A9 9 0 0 1 17 3Z"
    fill="#e4d783" stroke="#777777"/>
    """

    nuage = """
    <path d="M7 25 C1 25 1 17 7 16
    C5 10 13 7 17 13 C20 7 29 10 29 16
    C37 14 39 25 32 25Z"
    fill="#999999" stroke="#333333" stroke-width="1.4"/>
    """

    pluie = """
    <g stroke="#287cb8" stroke-width="2">
    <path d="M10 28L7 34 M20 28L17 34 M30 28L27 34"/>
    </g>
    """

    neige = """
    <g stroke="#333333" stroke-width="1.2">
    <path d="M10 27V35 M6 29L14 33 M6 33L14 29"/>
    <path d="M21 27V35 M17 29L25 33 M17 33L25 29"/>
    <path d="M32 27V35 M28 29L36 33 M28 33L36 29"/>
    </g>
    """

    inconnu = """
    <text x="20" y="23" text-anchor="middle"
    font-size="12">ND</text>
    """

    if not np.isfinite(journee):
        astre = ""
    else:
        astre = soleil if journee >= 0.5 else lune

    if meteo == "Soleil":

        contenu = (
            '<g transform="translate(7,5)">'
            + astre + '</g>'
        ) if astre else inconnu

    elif meteo == "Éclaircies":
        contenu = astre + nuage

    elif meteo == "Nuageux":
        contenu = nuage

    elif meteo == "Pluie":
        contenu = nuage + pluie

    elif meteo == "Neige":
        contenu = nuage + neige

    elif meteo == "Mixte":
        contenu = nuage + pluie + neige

    else:
        contenu = inconnu

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" '
        'viewBox="0 0 40 38" class="picto" '
        'role="img" aria-label="' + meteo + '">'
        + contenu + '</svg>'
    )


# ============================================================
# COULEURS DES TABLEAUX
# ============================================================

def couleur_temperature(t):

    if not np.isfinite(t):
        return "#ffffff"

    seuils = [
        -15, -10, -7, -5, -3,
        0, 3, 5, 10, 15, 20, 25
    ]

    couleurs = [
        "#8981d5", "#8194e8", "#5897e8",
        "#359ee7", "#25b2e8", "#51cbed",
        "#a0e8ef", "#b9e8ca", "#d9e8a4",
        "#f3e59b", "#f6ca83", "#efa36d",
        "#e77e70"
    ]

    return couleurs[np.searchsorted(seuils, t)]


def couleur_precipitation(p):

    if not np.isfinite(p):
        return "#ffffff"

    seuils = [0.01, 0.5, 2, 5, 10]

    couleurs = [
        "#d4f5f5", "#bce9e7", "#8bd5d2",
        "#65bfbf", "#6ca9d6", "#8492d6"
    ]

    return couleurs[np.searchsorted(seuils, p)]


def couleur_vent(v):

    if not np.isfinite(v):
        return "#ffffff"

    seuils = [15, 30, 50, 70]

    couleurs = [
        "#b6e4ef", "#a1d6e5", "#e5dca0",
        "#efb78c", "#e99191"
    ]

    return couleurs[np.searchsorted(seuils, v)]


def couleur_humidite(h):

    if not np.isfinite(h):
        return "#ffffff"

    gris = max(125, min(245, int(245 - 1.15 * h)))

    return f"rgb({gris},{gris},{gris})"


def direction_vent(d):

    if not np.isfinite(d):
        return "ND"

    fleches = [
        "↓", "↙", "←", "↖",
        "↑", "↗", "→", "↘"
    ]

    return fleches[int((d + 22.5) // 45) % 8]


# ============================================================
# RESUME SUR 10 JOURS
# ============================================================

def resume(data, z):

    P = data["P"]
    dates = data["dates"]

    resultat = []

    for i in range(0, DUREE, 24):

        idx = np.arange(i, i + 24)

        T = P[z]["temperature_2m"]["m"][idx]

        meteo = type_temps(P, z, idx)

        debut = dates[i] - pd.Timedelta(hours=1)
        fin = dates[i + 23]

        resultat.append({
            "jour": "J+" + str(i // 24),
            "date": debut.strftime("%d/%m"),
            "periode": (
                debut.strftime("%d/%m %Hh")
                + " - "
                + fin.strftime("%d/%m %Hh")
            ),
            "min": nombre(minimum(T)),
            "max": nombre(maximum(T)),
            "icone": pictogramme(meteo),
            "temps": meteo
        })

    return resultat


# ============================================================
# TABLEAU METEOROLOGIQUE
# ============================================================

def tableau(data, z):

    P = data["P"]
    dates = data["dates"]
    dates_utc = data["dates_utc"]

    groupes = {}
    precedent = -1

    for i, d in enumerate(dates):

        intervalle = 3 if i < 48 else 6

        if dates_utc[i].hour % intervalle != 0:
            if i != DUREE - 1:
                continue

        idx = np.arange(precedent + 1, i + 1)

        T = P[z]["temperature_2m"]["m"][i]
        V = P[z]["wind_speed_10m"]["m"][i]
        R = maximum(P[z]["wind_gusts_10m"]["m"][idx])
        H = P[z]["relative_humidity_2m"]["m"][i]

        pression = P[z]["pressure_msl"]["m"][i]
        direction = P[z]["wind_direction_10m"]["m"][i]

        precipitation = somme(
            P[z]["precipitation"]["m"][idx]
        )

        meteo = type_temps(P, z, np.array([i]))
        journee = P[z]["is_day"]["m"][i]

        cle = d.strftime("%Y-%m-%d")

        if cle not in groupes:

            groupes[cle] = {
                "jour": JOURS[d.weekday()][:3],
                "date": d.strftime("%d/%m"),
                "lignes": []
            }

        groupes[cle]["lignes"].append({

            "heure": d.strftime("%H:%M"),
            "temperature": nombre(T),
            "couleur_T": couleur_temperature(T),
            "direction": direction_vent(direction),
            "vent": nombre(V),
            "couleur_V": couleur_vent(V),
            "rafales": nombre(R),
            "couleur_R": couleur_vent(R),

            "precipitation": (
                "--" if precipitation == 0
                else nombre(precipitation, 1)
            ),

            "couleur_P": couleur_precipitation(
                precipitation
            ),

            "periode": len(idx),
            "humidite": nombre(H),
            "couleur_H": couleur_humidite(H),
            "pression": nombre(pression),
            "icone": pictogramme(meteo, journee),
            "temps": meteo,

            "nombre_modeles": int(
                P[z]["temperature_2m"]["n"][i]
            ),

            "long_terme": i >= 120
        })

        precedent = i

    return list(groupes.values())


# ============================================================
# NEIGE SUR 48 HEURES
# ============================================================

def bulletin_neige(data, z):

    dates = data["dates"]
    neige = data["P"][z]["neige"]["m"]

    resultat = []

    for i in range(0, 48, 12):

        debut = dates[i] - pd.Timedelta(hours=1)
        fin = dates[i + 11]

        valeur = somme(neige[i:i+12])

        resultat.append({
            "periode": (
                debut.strftime("%d/%m %Hh")
                + " - "
                + fin.strftime("%d/%m %Hh")
            ),
            "neige": quantite_neige(valeur)
        })

    return resultat


# ============================================================
# GRAPHIQUES
# ============================================================

def image_graphique(fig):

    tampon = BytesIO()

    fig.savefig(
        tampon,
        format="png",
        dpi=115,
        bbox_inches="tight",
        facecolor="white"
    )

    plt.close(fig)

    return base64.b64encode(
        tampon.getvalue()
    ).decode("ascii")


def style_graphe(ax, x, unite, intervalle):

    ax.set_ylabel(unite)
    ax.set_xlim(x[0], x[-1])

    ax.grid(
        True,
        color="#cccccc",
        linewidth=0.6
    )

    ax.xaxis.set_major_locator(
        mdates.HourLocator(
            interval=intervalle,
            tz=x.tz
        )
    )

    ax.xaxis.set_major_formatter(
        mdates.DateFormatter(
            "%d/%m\n%Hh",
            tz=x.tz
        )
    )

    ax.legend(frameon=False, loc="best")


def graphe_temperature(data, z):

    fig, ax = plt.subplots(figsize=(9, 3))

    x = data["dates"]
    s = SITES[z]
    T = data["P"][z]["temperature_2m"]

    ax.plot(
        x, T["m"],
        color=s["couleur"],
        linewidth=1.6,
        label=f"{s['nom']} ({z} m)"
    )

    ax.fill_between(
        x, T["bas"], T["haut"],
        color=s["couleur"],
        alpha=0.13,
        label="Dispersion des modèles"
    )

    ax.axhline(
        0,
        color="black",
        linestyle="--",
        linewidth=0.8
    )

    ax.axvspan(
        x[120], x[-1],
        color="#dddddd",
        alpha=0.25
    )

    ax.axvline(
        x[120],
        color="#888888",
        linestyle=":"
    )

    style_graphe(ax, x, "Température (°C)", 24)

    fig.tight_layout()

    return image_graphique(fig)


def graphe_limite(data, z):

    fig, ax = plt.subplots(figsize=(9, 2.8))

    x = data["dates"][:48]
    L = data["L"][z][:48]

    ax.plot(
        x, L,
        color="black",
        marker=".",
        markersize=4,
        linewidth=1.6,
        label="Limite pluie-neige estimée"
    )

    ax.plot(
        x,
        data["P"][z]["freezing_level_height"]["m"][:48],
        color="#777777",
        linestyle="--",
        label="Isotherme 0 °C"
    )

    ax.axhline(
        z,
        color=SITES[z]["couleur"],
        linestyle=":",
        label=f"Altitude : {z} m"
    )

    if not np.isfinite(L).any():

        ax.text(
            0.5, 0.05,
            "Aucune estimation retenue",
            transform=ax.transAxes,
            ha="center",
            fontsize=9
        )

    style_graphe(ax, x, "Altitude (m)", 6)

    fig.tight_layout()

    return image_graphique(fig)


# ============================================================
# PREPARATION DES PAGES
# ============================================================

def preparer_site():

    data = calcul()

    pages = {}

    for z in SITES:

        pages[z] = {
            "bulletin": bulletin_general(data, z),
            "resume": resume(data, z),
            "tableau": tableau(data, z),
            "neige": bulletin_neige(data, z),
            "temperature": graphe_temperature(data, z),
            "limite": graphe_limite(data, z)
        }

    return {
        "pages": pages,
        "modeles": data["modeles"],
        "erreurs": data["erreurs"],
        "heure": data["heure"].strftime(
            "%d/%m/%Y à %H:%M"
        ),
        "nombre_modeles": len(data["modeles"]),
        "total_modeles": len(MODELES)
    }


# ============================================================
# INTERFACE HTML
# ============================================================

HTML = """
<!DOCTYPE html>
<html lang="fr">

<head>

<meta charset="UTF-8">

<meta name="viewport"
      content="width=device-width, initial-scale=1">

<title>Météo Megève – {% if altitude == 2000 %}Côte 2000 : {% endif %}prévisions météo et neige à 10 jours</title>

<meta name="description" content="Prévisions météorologiques multi-modèles pour {{ station.nom }}, à {{ altitude }} mètres : températures, neige, vent et limite pluie-neige dans les Alpes.">
{% if statique %}
<link rel="canonical" href="{{ canonique }}">
<meta property="og:title" content="Météo Megève – {{ station.nom }} {{ altitude }} m">
<meta property="og:description" content="Prévisions météo locales et neige à dix jours.">
<meta property="og:url" content="{{ canonique }}">
{% endif %}

<style>

* {
    box-sizing: border-box;
}

body {
    margin: 0;
    background: #d9f1f0;
    color: black;
    font-family: Arial, Helvetica, sans-serif;
    font-size: 13px;
}

main {
    max-width: 1000px;
    margin: auto;
    padding: 10px;
}

header {
    text-align: center;
    position: relative;
    min-height: 85px;
}

.logo-megeve {
    position: absolute;
    top: 0;
    right: 3px;
    width: 125px;
    height: auto;
    mix-blend-mode: multiply;
}

header .titre-site {
    padding: 0 135px;
}

@media (max-width: 650px) {
    .logo-megeve {
        width: 88px;
        right: 0;
    }
    header .titre-site {
        padding: 0 94px 0 3px;
    }
}

h1 {
    font-size: 28px;
    font-weight: normal;
    margin: 15px 0 8px;
}

h2 {
    font-size: 17px;
    font-weight: normal;
    text-align: center;
    margin: 25px 0 10px;
}

.infos {
    font-size: 12px;
    text-align: center;
    line-height: 1.5;
}

.navigation {
    display: flex;
    justify-content: center;
    gap: 4px;
    margin: 20px 0;
    position: sticky;
    top: 0;
    z-index: 10;
    background: #d9f1f0;
    padding: 8px;
    border-bottom: 1px solid #999999;
}

.navigation a {
    text-decoration: none;
    color: black;
    background: #eeeeee;
    border: 1px solid #888888;
    padding: 10px 24px;
    font-size: 14px;
}

.navigation a.actif {
    background: #b6b0ec;
    font-weight: bold;
}

button {
    background: #eeeeee;
    border: 1px solid #888888;
    color: black;
    padding: 5px 15px;
    font-family: Arial;
    cursor: pointer;
}

/* BULLETIN */

.bulletin {
    max-width: 900px;
    margin: 15px auto 25px;
    border: 1px solid #999999;
    background: #f7faf9;
}

.bulletin-titre {
    background: #b6b0ec;
    border-bottom: 1px solid #999999;
    padding: 9px;
    text-align: center;
    font-size: 15px;
    font-weight: bold;
}

.bulletin-date {
    font-size: 11px;
    color: #555555;
    padding: 10px 15px 0;
}

.bulletin-contenu {
    padding: 5px 15px 12px;
    font-size: 13px;
    line-height: 1.55;
}

.bulletin-contenu p {
    margin: 10px 0;
}

.bulletin-note {
    font-size: 11px;
    color: #555555;
    border-top: 1px solid #cccccc;
    padding: 8px 15px;
}

/* TABLEAUX */

.table-container {
    width: 100%;
    overflow-x: auto;
}

table {
    border-collapse: collapse;
    margin: 10px auto;
    font-size: 13px;
}

th, td {
    border: 1px solid #999999;
    padding: 5px 6px;
    text-align: center;
    font-weight: normal;
    white-space: nowrap;
    color: black;
}

th {
    background: #b6b0ec;
}

.resume {
    width: 100%;
    min-width: 650px;
    max-width: 900px;
    background: #e8f4f4;
}

.resume td {
    width: 10%;
}

.resume .picto {
    width: 40px;
    height: 35px;
}

.tmax {
    font-weight: bold;
}

.meteo {
    width: 100%;
    max-width: 900px;
}

.jour-pair {
    background: #cef4f5;
}

.jour-impair {
    background: #dfebf7;
}

.date {
    vertical-align: middle;
    line-height: 1.5;
    width: 55px;
}

.direction {
    font-size: 22px;
    font-weight: bold;
    line-height: 1;
    background: #b6e4ef;
    padding: 0;
}

.picto {
    display: block;
    margin: auto;
    width: 35px;
    height: 29px;
}

.cellule-picto {
    padding: 0 4px;
    width: 45px;
}

.echeance-lointaine {
    background: #e5e5e5;
}

.neige {
    width: 100%;
    max-width: 650px;
    background: #edf5f5;
}

.neige td {
    white-space: normal;
}

.graphique {
    display: block;
    width: 100%;
    max-width: 850px;
    margin: 10px auto;
    border: 1px solid #aaaaaa;
    background: white;
}

.separation {
    border-top: 1px solid #999999;
    margin: 25px 0 15px;
}

footer {
    font-size: 11px;
    text-align: center;
    border-top: 1px solid #999999;
    padding: 15px 0;
    margin-top: 25px;
    line-height: 1.5;
}

@media (max-width: 650px) {

    main {
        padding: 5px;
    }

    h1 {
        font-size: 24px;
    }

    h2 {
        font-size: 15px;
    }

    .navigation a {
        padding: 9px 14px;
        font-size: 12px;
    }

    .bulletin-contenu {
        font-size: 12px;
        padding: 5px 10px;
    }

    .meteo {
        min-width: 520px;
    }

    table {
        font-size: 11px;
    }

    th, td {
        padding: 4px 3px;
    }

    .direction {
        font-size: 18px;
    }

    .picto {
        width: 28px;
        height: 24px;
    }
}

</style>

</head>

<body>

<main>

<header>

<img class="logo-megeve" src="data:image/png;base64,{{ logo }}"
     alt="Logo Météo Megève" width="125" height="74">

<div class="titre-site">
<h1>Météo Megève</h1>

Prévisions météorologiques multi-modèles à 10 jours
</div>

<p class="infos">

Actualisé le {{ heure }}<br>

{{ nombre_modeles }} modèles disponibles sur {{ total_modeles }}

</p>

{% if statique %}
<button type="button" onclick="window.location.reload()">Actualiser la page</button>
<p class="infos">Prévisions recalculées automatiquement toutes les trois heures.</p>
{% else %}

<form action="/" method="get">

<input type="hidden" name="site" value="{{ altitude }}">

<button name="refresh" value="1">
Actualiser les prévisions
</button>

</form>
{% endif %}

{% if stale %}

<p class="infos">
Actualisation impossible. Anciennes prévisions conservées.
</p>

{% endif %}

</header>

<!-- MENU -->

<nav class="navigation">

<a href="{{ './' if statique else '/?site=1100' }}"
class="{{ 'actif' if altitude == 1100 else '' }}">
Megève - 1100 m
</a>

<a href="{{ 'cote-2000.html' if statique else '/?site=2000' }}"
class="{{ 'actif' if altitude == 2000 else '' }}">
Côte 2000 - 2000 m
</a>

</nav>

<!-- BULLETIN METEOROLOGIQUE -->

<section class="bulletin">

<div class="bulletin-titre">
Bulletin météorologique - {{ station.nom }}
</div>

<div class="bulletin-date">
Établi automatiquement le {{ heure }}
</div>

<div class="bulletin-contenu">

{% for ligne in page.bulletin %}

<p>
<strong>{{ ligne.titre }} :</strong>
{{ ligne.texte }}
</p>

{% endfor %}

</div>

<div class="bulletin-note">

Synthèse automatique des modèles numériques.
Les quantités de neige sont indicatives.
La tendance à longue échéance reste incertaine.

</div>

</section>

<!-- RESUME SUR 10 JOURS -->

<h2>{{ station.nom }} - Prévisions à 10 jours</h2>

<div class="table-container">

<table class="resume">

<tr>

{% for j in page.resume %}

<th title="{{ j.periode }}">
{{ j.jour }}<br>{{ j.date }}
</th>

{% endfor %}

</tr>

<tr>

{% for j in page.resume %}

<td title="{{ j.temps }}">
{{ j.icone | safe }}
</td>

{% endfor %}

</tr>

<tr>

{% for j in page.resume %}

<td>{{ j.min }} °C</td>

{% endfor %}

</tr>

<tr>

{% for j in page.resume %}

<td class="tmax">{{ j.max }} °C</td>

{% endfor %}

</tr>

</table>

</div>

<p class="infos">

Périodes successives de 24 heures.
Températures minimales et maximales.

</p>

<!-- TABLEAU DETAILLE -->

<h2>Prévisions détaillées - {{ altitude }} mètres</h2>

<div class="table-container">

<table class="meteo">

<thead>

<tr>

<th rowspan="2">Jour</th>
<th rowspan="2">Heure</th>
<th rowspan="2">Temp.</th>
<th colspan="3">Vent km/h</th>
<th rowspan="2">Précip.</th>
<th rowspan="2">Humidité</th>
<th rowspan="2">Pression</th>
<th rowspan="2">Temps</th>

</tr>

<tr>

<th>dir.</th>
<th>moy.</th>
<th>raf.</th>

</tr>

</thead>

<tbody>

{% for jour in page.tableau %}

{% set classe = loop.cycle('jour-pair', 'jour-impair') %}

{% for c in jour.lignes %}

<tr class="{{ classe }}">

{% if loop.first %}

<td rowspan="{{ jour.lignes | length }}" class="date">
{{ jour.jour }}<br>{{ jour.date }}
</td>

{% endif %}

<td class="{{ 'echeance-lointaine' if c.long_terme else '' }}">
{{ c.heure }}
</td>

<td style="background: {{ c.couleur_T }}"
title="{{ c.nombre_modeles }} modèles pour la température">
{{ c.temperature }} °C
</td>

<td class="direction">{{ c.direction }}</td>

<td style="background: {{ c.couleur_V }}">
{{ c.vent }}
</td>

<td style="background: {{ c.couleur_R }}">
{{ c.rafales }}
</td>

<td style="background: {{ c.couleur_P }}"
title="Précipitations sur {{ c.periode }} heures">

{% if c.precipitation in ["--", "ND"] %}

{{ c.precipitation }}

{% else %}

{{ c.precipitation }} mm

{% endif %}

</td>

<td style="background: {{ c.couleur_H }}">
{{ c.humidite }} %
</td>

<td>{{ c.pression }} hPa</td>

<td class="cellule-picto" title="{{ c.temps }}">
{{ c.icone | safe }}
</td>

</tr>

{% endfor %}

{% endfor %}

</tbody>

</table>

</div>

<p class="infos">

Heures locales françaises.
Échéances de 3 heures à court terme, puis de 6 heures.<br>

Précipitations depuis l'échéance précédente.
Rafales maximales sur la même période.<br>

-- : aucune précipitation.
ND : donnée indisponible.<br>

Les heures grisées correspondent aux échéances
au-delà de cinq jours.

</p>

<!-- NEIGE -->

<div class="separation"></div>

<h2>Chutes de neige - Prochaines 48 heures</h2>

<div class="table-container">

<table class="neige">

<tr>

<th>Période</th>
<th>Neige fraîche envisagée</th>

</tr>

{% for ligne in page.neige %}

<tr>

<td>{{ ligne.periode }}</td>
<td>{{ ligne.neige }}</td>

</tr>

{% endfor %}

</table>

</div>

<p class="infos">

Estimations par périodes indépendantes de 12 heures.
Il ne s'agit pas de la hauteur de neige au sol.

</p>

<!-- GRAPHIQUES -->

<div class="separation"></div>

<h2>Évolution des températures - 10 jours</h2>

<img class="graphique"
alt="Prévisions de température"
loading="lazy"
src="data:image/png;base64,{{ page.temperature }}">

<p class="infos">

La zone colorée représente la dispersion des modèles.
La zone grise correspond aux échéances au-delà de J+5.

</p>

<h2>Limite pluie-neige - 48 heures</h2>

<img class="graphique"
alt="Limite pluie-neige et isotherme zéro degré"
loading="lazy"
src="data:image/png;base64,{{ page.limite }}">

<!-- INFORMATIONS -->

<footer>

<p>
Modèles utilisés : {{ modeles | join(", ") }}
</p>

{% if erreurs %}

<p>
Modèles indisponibles : {{ erreurs.keys() | join(", ") }}
</p>

{% endif %}

<p>

Sources : <a href="https://open-meteo.com/" style="color:inherit">Open-Meteo</a>
(<a href="https://creativecommons.org/licenses/by/4.0/" style="color:inherit">CC BY 4.0</a>),
MétéoSuisse, Météo-France, ECMWF et modèles internationaux.
Données transformées par Météo Megève.

</p>

<p>

Prévisions expérimentales issues d'une fusion
pondérée de modèles numériques.

Pondérations non calibrées sur des observations locales.
Coordonnées de Côte 2000 approximatives.

La dispersion des modèles ne constitue pas
un intervalle de confiance validé.
Ne pas utiliser ces prévisions pour des décisions de sécurité en montagne.

</p>

<p>

Météo Megève - Version 12.0<br>
Auteur : Théophile Paget

</p>

</footer>

</main>

</body>

</html>
"""


# ============================================================
# CACHE
# ============================================================

CACHE = {
    "data": None,
    "heure": 0
}

VERROU = Lock()

DUREE_CACHE = 1800


def obtenir_donnees(force=False):

    with VERROU:

        age = time.time() - CACHE["heure"]

        if (
            force
            or CACHE["data"] is None
            or age > DUREE_CACHE
        ):

            nouvelles_donnees = preparer_site()

            CACHE["data"] = nouvelles_donnees
            CACHE["heure"] = time.time()

        return CACHE["data"]


# ============================================================
# SERVEUR LOCAL
# ============================================================

@app.route("/")
def accueil():

    altitude = request.args.get(
        "site", default=1100, type=int
    )

    if altitude not in SITES:
        altitude = 1100

    force = request.args.get("refresh") == "1"

    stale = False

    try:

        data = obtenir_donnees(force)

    except Exception as e:

        if CACHE["data"] is None:

            return render_template_string(
                """
                <h1>Météo Megève</h1>
                <p>Prévisions indisponibles.</p>
                <p>{{ erreur }}</p>
                <a href="/">Réessayer</a>
                """,
                erreur=str(e)
            ), 503

        data = CACHE["data"]
        stale = True

    return render_template_string(
        HTML,
        altitude=altitude,
        station=SITES[altitude],
        page=data["pages"][altitude],
        heure=data["heure"],
        modeles=data["modeles"],
        erreurs=data["erreurs"],
        nombre_modeles=data["nombre_modeles"],
        total_modeles=data["total_modeles"],
        stale=stale,
        logo=LOGO,
        statique=False
    )


# ============================================================
# EXPORT STATIQUE POUR GITHUB PAGES
# ============================================================

def adresse_site():
    # Le dépôt GitHub existant fournit user/repo dans GITHUB_REPOSITORY.
    # Une URL personnalisée peut aussi être configurée via METEO_SITE_URL.
    url = os.environ.get("METEO_SITE_URL")
    if url:
        return url.rstrip("/") + "/"
    depot = os.environ.get("GITHUB_REPOSITORY", "npfvtwvws8-a11y/meteo-megeve")
    proprietaire, nom = depot.split("/", 1)
    if nom.lower() == f"{proprietaire.lower()}.github.io":
        return f"https://{proprietaire.lower()}.github.io/"
    return f"https://{proprietaire.lower()}.github.io/{nom}/"


def publier_site():
    # Même calcul et même rendu Jinja que la V12 locale.
    # Si le calcul échoue, GitHub Actions conserve la publication précédente.
    data = preparer_site()
    dossier = Path(__file__).resolve().parent
    destination = dossier / "public"
    destination.mkdir(exist_ok=True)
    base = adresse_site()
    pages = {1100: "index.html", 2000: "cote-2000.html"}
    urls = {1100: base, 2000: base + "cote-2000.html"}

    with app.app_context():
        for altitude, nom in pages.items():
            html = render_template_string(
                HTML,
                altitude=altitude,
                station=SITES[altitude],
                page=data["pages"][altitude],
                heure=data["heure"],
                modeles=data["modeles"],
                erreurs=data["erreurs"],
                nombre_modeles=data["nombre_modeles"],
                total_modeles=data["total_modeles"],
                stale=False,
                logo=LOGO,
                statique=True,
                canonique=urls[altitude]
            )
            (destination / nom).write_text(html, encoding="utf-8")

    date = datetime.now(timezone.utc).isoformat(timespec="seconds")
    entrees = "\n".join(
        f"  <url><loc>{escape(url)}</loc><lastmod>{date}</lastmod></url>"
        for url in urls.values()
    )
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + entrees + '\n</urlset>\n'
    )
    (destination / "sitemap.xml").write_text(sitemap, encoding="utf-8")

    # Quand Google Search Console fournit un fichier google....html,
    # le télécharger dans le dépôt, à côté de meteo.py. Il est publié
    # à l'identique lors de chaque calcul (validation de propriété).
    for fichier in dossier.glob("google*.html"):
        if fichier.is_file() and re.fullmatch(r"google[A-Za-z0-9]+\.html", fichier.name):
            shutil.copyfile(fichier, destination / fichier.name)

    print("Publication prête :", destination)
    print("Adresse :", base)
    print("Sitemap :", base + "sitemap.xml")


# ============================================================
# LANCEMENT
# ============================================================

if __name__ == "__main__" and (
    os.environ.get("GITHUB_ACTIONS") == "true" or "--web" in sys.argv
):
    publier_site()

elif __name__ == "__main__":

    adresse = "http://127.0.0.1:5000"

    print("=" * 50)
    print("METEO MEGEVE")
    print("Version 12.0")
    print("Auteur : Théophile Paget")
    print("Adresse :", adresse)
    print("=" * 50)

    Timer(
        1.5,
        lambda: webbrowser.open(adresse)
    ).start()

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False,
        use_reloader=False
    )
