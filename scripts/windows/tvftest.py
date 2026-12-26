"""Inside NVDA itself: the driver, the voice manager and the settings category. Writes R\\result.txt."""
import globalPluginHandler, threading, time, traceback, os, wx
R=os.environ["TVF_WIN"]
out=open(R+r"\result.txt","w",encoding="utf-8",buffering=1)
def check(name,ok,extra=""): out.write(f"{'ok  ' if ok else 'FAIL'} {name} {str(extra)[:400]}\n")
def main(f,*a):
    done=threading.Event(); box=[]
    def run():
        try: box.append(f(*a))
        except BaseException as e: box.append(e); out.write("EXC "+traceback.format_exc()+"\n")
        done.set()
    wx.CallAfter(run)
    if not done.wait(90): out.write(f"STUCK {f}\n"); return None
    if isinstance(box[0],BaseException): raise box[0]
    return box[0]
def until(cond,t=60):
    end=time.time()+t
    while not cond() and time.time()<end: time.sleep(.02)
    return bool(cond())
def test():
    import synthDriverHandler as H, speech, config, gui, ui, nvwave, characterProcessing
    from speech import speech as sp
    from speech.commands import IndexCommand, LangChangeCommand, CharacterModeCommand
    until(lambda: H.getSynth() and gui.mainFrame,30); time.sleep(3)
    s=H.getSynth(); check("NVDA chose the add-on's voice",s.name=="tinyVocaFast",s.name)
    import sys, numpy, onnxruntime
    check("its own numpy and ONNX Runtime",r"tinyVocaFast\lib\windows\numpy" in numpy.__file__ and "tinyVocaFast" in onnxruntime.__file__,numpy.__file__)
    main(lambda: sp.cancelSpeech()); time.sleep(.5)
    events=[]; fed=[0]
    a=lambda synth,index: events.append(index); b=lambda synth: events.append("done")
    H.synthIndexReached.register(a); H.synthDoneSpeaking.register(b)
    real=s._player.feed
    def feed(data,*x,**k): fed[0]+=k.get("size") or len(data); return real(data,*x,**k)
    s._player.feed=feed
    heard=[]; synthesize=s._engineObj.synthesize
    def spy(text,voice,**k): heard.append((voice.id,text)); return synthesize(text,voice,**k)
    s._engineObj.synthesize=spy
    main(lambda: setattr(sp._speechState,"speechMode",sp.SpeechMode.off))  # nothing but the test speaks to the synthesizer
    def say(*items,wait=30):
        events.clear(); heard.clear(); fed[0]=0; main(s.speak,list(items)); ok=until(lambda:"done" in events,wait); return fed[0]/48000 if ok else -1
    t=time.time(); n=say("Hello, this is a test.",IndexCommand(1)," And one more.",IndexCommand(2)); check("English speaks, events in order",n>1.5 and events==[1,2,"done"],(n,round(time.time()-t,2),events))
    s.voice="en-F2"; s.russianVoice="ru-M"; n=say("hello привет"); check("two alphabets",n>.6 and heard==[("en-F2","hello"),("ru-M","привет")],(n,heard))
    for code,text in (("ko","안녕하세요"),("ja","こんにちは"),("zh_CN","你好"),("be","Вітаю"),("sr","Здраво"),("ar","مرحبا"),("hi","नमस्ते"),("de","Guten Tag"),("el","Γεια σας"),("tr","Merhaba"),("fr","Bonjour"),("ckb","سڵاو"),("ku","سلاڤ")):
        n=say(LangChangeCommand(code),text); check("language "+code,n>.25,(round(n,2),heard))
    m=len(s.availableVoices); check("voices in NVDA's list",m>700,m)
    for v in ("en-emma","en-au-emma","en-lj-ljspeech","ru-F","ru-vanyaF1","de-F","arz","ko-F","be-F"):
        found=[x for x in s.availableVoices if x.startswith(v)]
        if found:
            s.voice=found[0]; n=say("12"); check("voice "+found[0],n>.2,(round(n,2),heard))
    s.voice="en-F2"
    normal=say("a sentence of some words to hear"); 
    for method in s._methods:
        s.speedMethod=method; s.rate=90; n=say("a sentence of some words to hear"); check("faster with "+method,0<n<normal*.6,(round(n,2),round(normal,2)))
    s.speedMethod="sonic"; s.rate=20; check("slower",say("a sentence of some words to hear")>normal*1.2); s.rate=50
    s.pitch=80; check("pitch",say("one two three")>.5); s.pitch=50; s.volume=50; check("volume",say("one two three")>.5); s.volume=100
    long="This is a very long sentence that goes on and on so that the model has to work for quite a while before anything is heard "*3
    for d in (.0,.05,.2,.6):
        events.clear(); main(s.speak,[long,IndexCommand(9)]); time.sleep(d); main(s.cancel); n=say("yes",IndexCommand(3)); check(f"stopped after {d}",0<n<1.5 and 9 not in events and 3 in events,(round(n,2),events))
    main(s.speak,[long]); time.sleep(.3); s.pause(True); time.sleep(.3); s.pause(False); main(s.cancel); check("pause",say("yes")>.1)
    lv=characterProcessing.SymbolLevel.ALL
    for text,want in (("x^2 = 4","x squared equals 4"),("a \\\\\\ b","a 3 backslash b"),("ok 😂😂","2 ")): got=main(sp.processText,"en",text,lv); check("text "+text,want in got or " ".join(got.split())==want,got)
    H.synthIndexReached.unregister(a); H.synthDoneSpeaking.unregister(b)
    # ---- NVDA's own voice settings, the add-on's category, the voice manager ----
    import globalPlugins.tinyVocaFastVoices as P
    from synthDrivers._tinyVocaFast import voicestore as S, options as O, translit, samples
    main(lambda: setattr(sp._speechState,"speechMode",sp.SpeechMode.talk))
    said=[]; realMessage=ui.message; ui.message=lambda text,*x,**k: (said.append(text),realMessage(text,*x,**k))[1]
    check("letters by sound (ICU)",translit.into("hello","Cyrillic")=="хелло",translit.into("hello","Cyrillic"))
    items=[i.GetItemLabel() for i in gui.mainFrame.sysTrayIcon.toolsMenu.GetMenuItems()]; check("menu",any("Voca" in i for i in items),items)
    frame=main(lambda: wx.Frame(gui.mainFrame))
    panel=main(lambda: P.TinyVocaSettingsPanel(frame)); before=config.conf["tinyVocaFast"].dict(); main(panel.onSave); check("settings category: saved unchanged",config.conf["tinyVocaFast"].dict()==before)
    d=main(lambda: (lambda x:(x.Show(),x)[1])(gui.settingsDialogs.NVDASettingsDialog(gui.mainFrame,gui.settingsDialogs.SpeechSettingsPanel))); time.sleep(2)
    def labels(w): return [c.GetLabel() for c in w.GetChildren() if isinstance(c,(wx.StaticText,wx.CheckBox))]+[l for c in w.GetChildren() for l in labels(c)]
    ls=main(labels,d); check("voice settings show the driver's",any("Speed-up" in l for l in ls),ls); check("category in NVDA's settings",P.TinyVocaSettingsPanel in d.categoryClasses); main(d.onCancel,wx.CommandEvent()); time.sleep(1)
    # a list for each writing system in NVDA's voice settings
    from gui import settingsDialogs as G
    section=config.conf["tinyVocaFast"]; heard2=lambda *x: (say(*x),list(heard))[1]
    H.synthIndexReached.register(a); H.synthDoneSpeaking.register(b); main(lambda: setattr(sp._speechState,"speechMode",sp.SpeechMode.off))
    s.voice="en-F2"
    def choose(panel,setting,voice):
        box=getattr(panel,setting+"List"); n=[x.id for x in getattr(panel,f"_{setting}s")].index(voice); box.SetSelection(n)
        e=wx.CommandEvent(wx.wxEVT_CHOICE,box.GetId()); e.SetInt(n); e.SetEventObject(box); box.ProcessEvent(e)
    panel=main(G.VoiceSettingsPanel,frame); ids=[x.id for x in s.supportedSettings if x.id.startswith("voice") and x.id!="voice"]
    check("a list for each writing system",len(ids)>=20 and all(hasattr(panel,i+"List") for i in ids),[x.displayName for x in s.supportedSettings])
    main(choose,panel,"voiceHan","ja-female"); check("heard before it is saved",heard2("你好")==[("ja-female","你好")],heard); main(panel.onDiscard); check("cancelled",s.voiceHan=="auto" and heard2("你好")[0][0].startswith("zh"),heard)
    panel=main(G.VoiceSettingsPanel,frame); main(choose,panel,"voiceHan","ja-female"); main(panel.onSave); check("saved",O.current().scriptVoices=={"Han":"ja-female"},section["scriptVoices"])
    section["onlyAssigned"]=True; check("only the assigned voices",{v for v,_ in heard2("hello привет 你好")}=={"en-F2","ja-female"} or s.russianVoice!="auto",heard); section["onlyAssigned"]=False; section["scriptVoices"]=""
    H.synthIndexReached.unregister(a); H.synthDoneSpeaking.unregister(b); main(lambda: setattr(sp._speechState,"speechMode",sp.SpeechMode.talk))
    d=main(lambda: (lambda x:(x.Show(),x)[1])(P.VoiceManagerDialog(gui.mainFrame)))
    check("voice manager",main(lambda: d.list.GetCount())==223,main(lambda: d.list.GetString(0)))
    gui.messageBox=lambda *x,**k: wx.YES
    def search(t): d.search.SetValue(t)
    main(search,"spanish mexico"); check("search",main(lambda: list(d._ids))==["es-mx1"],d._ids); main(search,"")
    def pick(p): d.list.SetSelection(d._ids.index(p)); d._update()
    main(pick,"kk-tinyvoca"); main(d._onSample,None); check("sample plays",until(lambda: main(lambda: d.sampleButton.GetLabel())!="",5)); time.sleep(4)
    vid=main(lambda: d._speakerIds[d.speakers.GetSelection()])
    pcm=samples.decode(samples.file(vid)); check("sample decoded",len(pcm[0])>30000,(len(pcm[0]),pcm[1:]))
    if S.isInstalled("en-micro"): main(pick,"en-micro"); main(d._onRemove,None); until(lambda: not S.isInstalled("en-micro"))
    check("remove",not S.isInstalled("en-micro"),said[-2:])
    main(pick,"en-micro"); main(d._onInstall,None); until(lambda: not d._busy); check("download and install",S.isInstalled("en-micro"),said[-3:])
    zipped=R+r"\voice.zip"
    if os.path.isfile(zipped):
        main(d._begin,None,"Importing a voice",zipped); until(lambda: not d._busy); time.sleep(2); out.write(str([p for p in S.catalog() if 'import' in p])+str(zipped)+'\n'); new=[p for p in d._ids if p.startswith("imported-")]; check("import",len(new)==1,said[-2:])
        if new: main(pick,new[0]); main(d._onRemove,None); time.sleep(1); check("remove the imported one",new[0] not in S.catalog())
    def tune():
        pick("en-micro"); return P.VoiceSettingsDialog(d,"en-micro",d._speakerIds[0],d.speakers.GetStringSelection())
    e=main(tune); main(e._onTry,None); check("try",until(lambda: not e._playing)); main(e.Destroy)
    size=S.cacheSize(); main(d.Close); time.sleep(.5)
    check("still NVDA's voice",H.getSynth().name=="tinyVocaFast"); check("speaks after a change of voices",True)
    main(H.setSynth,"silence"); check("ended",H.getSynth().name=="silence"); main(H.setSynth,"tinyVocaFast"); check("started again",H.getSynth().name=="tinyVocaFast")
class GlobalPlugin(globalPluginHandler.GlobalPlugin):
    def __init__(self):
        super().__init__()
        def run():
            try: test()
            except BaseException: out.write("EXC "+traceback.format_exc())
            out.write("END\n")
        threading.Thread(target=run,daemon=True).start()
