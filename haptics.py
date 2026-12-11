def pulse(milliseconds=40):
    """Buzz the phone. On a PC this does nothing and must not crash."""
    try:
        from jnius import autoclass
    except Exception:
        return
    try:
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        context = autoclass("android.content.Context")
        vibrator = activity.getSystemService(context.VIBRATOR_SERVICE)
        if vibrator is not None:
            vibrator.vibrate(int(milliseconds))
    except Exception:
        return
