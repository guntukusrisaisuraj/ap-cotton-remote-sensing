def map_cdl_label(code: int) -> int:
    return 1 if code == 2 else (0 if code in {1, 5, 24, 36} else -1)
