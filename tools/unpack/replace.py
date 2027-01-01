"""a finished file takes the place of the old one"""
import os, time


def replace(new, old):
    for wait in (.1, .3, 1, 3, 0):             # on Windows a virus scanner can hold a new file for a moment
        try: return os.replace(new, old)
        except PermissionError:
            if not wait: raise
            time.sleep(wait)
