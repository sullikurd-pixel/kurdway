from pathlib import Path
ROOT=Path(__file__).resolve().parent

def test_voice_controls_and_local_only():
    html=(ROOT/"maps.html").read_text()
    script=(ROOT/"route-ui.js").read_text()
    for name in ("voiceSettings","voiceEnabled","voiceLanguage","voiceStatus","voiceTest"):
        assert html.count('id="'+name+'"')==1
    assert "v.localService" in script
    assert "if(!v||!t)return" in script
    assert "kurdway:gps-fix" in script
    assert "kurdway:gps-fix" in (ROOT/"maps.js").read_text()
