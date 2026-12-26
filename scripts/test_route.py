import sys; sys.path.insert(0,sys.argv[1]+"/synthDrivers"); sys.stdout.reconfigure(encoding="utf-8")
from _tinyVocaFast import engine as E, options as O, reader as R
from types import SimpleNamespace as N
have={}
for v in E.availableVoices(): have.setdefault(v.language,v)
r=R.Reader(E.Engine(),print); bad=0
def go(main,langs,text,want,chosen=None):
    global bad
    vs=[have[l] for l in langs]; o=N(scriptVoices={"Cyrillic":have[chosen].id} if chosen else {},onlyAssigned=False)
    got=[(v.language,t.strip()) for v,t in r.runs(text,have[main],o,vs,lambda l:have[l])]; ok=got==want; bad+=not ok
    print("ok  " if ok else "FAIL",main,langs,chosen,got)
go("en",["en","be","kk"],"Вітаю",[("be","Вітаю")])
go("en",["en","ru","be","kk"],"Вітаю",[("be","Вітаю")],"be")
go("en",["en","ru","be","kk"],"Вітаю",[("kk","Вітаю")])
go("en",["en","be","kk"],"hello Вітаю",[("en","hello"),("be","Вітаю")])
go("be",["be","kk"],"Вітаю, добры дзень",[("be","Вітаю, добры дзень")])
go("en",["en","be","kk"],"Мен қазақша сөйлеймін",[("kk","Мен қазақша сөйлеймін")])
go("be",["be","kk"],"Мен қазақша сөйлеймін",[("kk","Мен қазақша сөйлеймін")])
go("kk",["kk","be"],"Біз үйдеміз",[("kk","Біз үйдеміз")]); go("kk",["kk","be"],"Білім",[("kk","Білім")])
go("ru",["ru","kk"],"Білім",[("kk","Білім")]); go("ru",["ru","kk"],"Привет, как дела",[("ru","Привет, как дела")])
# Chinese characters beside kana: the Japanese voice, or without one the Chinese voice
go("en",["en","zh"],"日本語、あいろぐ",[("zh","日本語、"),("en","あいろぐ")]); go("en",["en","zh","ja"],"日本語、あいろぐ",[("ja","日本語、あいろぐ")])
go("zh",["zh","ja"],"日本語、あいろぐ",[("ja","日本語、あいろぐ")]); go("en",["en","zh","ja"],"中文",[("zh","中文")])
go("en",["en","zh","ja"],"约翰・史密斯",[("zh","约翰・史密斯")]); go("en",["en","zh","ja"],"日本ｱｲ",[("ja","日本ｱｲ")])  # the dot is no kana, half-width kana are
# only the voices the user assigned
def only(selected,langs,assigned,text,want,marked=None,on=True):
    global bad
    vs=[have[l] for l in langs]; o=N(scriptVoices={s:have[l].id for s,l in assigned.items()},onlyAssigned=on)
    u=R.usable(vs,o,have[selected].id,"auto"); pair=lambda m:lambda l:E.pairedVoice(m,l,{},{},u)
    main=R.voiceFor(have[selected],marked,o,u,pair(have[selected])) if marked else have[selected]
    got=[(v.language,t.strip()) for v,t in r.runs(text,main,o,u,pair(main))]; ok=got==want; bad+=not ok
    print("ok  " if ok else "FAIL",selected,langs,assigned,marked,on,got)
L=["en","ru","zh","ja","ar","de","kk"]
only("en",L,{},"hi привет",[("en","hi привет")]); only("en",L,{},"hi привет",[("en","hi"),("ru","привет")],on=False)
only("en",L,{"Cyrillic":"ru"},"hi привет",[("en","hi"),("ru","привет")]); only("en",L,{"Cyrillic":"ru"},"Білім",[("ru","Білім")])
only("en",L,{"Kana":"ja"},"中文",[("ja","中文")]); only("en",L,{"Kana":"ja","Han":"zh"},"中文",[("zh","中文")])
only("en",L,{"Kana":"ja"},"中文",[("ja","中文")],"zh_CN"); only("en",L,{},"你好",[("en","你好")],"zh_CN")
only("en",L,{},"你好",[("zh","你好")],"zh_CN",False); only("en",L,{},"Hallo",[("en","Hallo")],"de"); only("en",L,{},"Hallo",[("de","Hallo")],"de_DE",False)
only("ru",L,{"Latin":"en"},"Hallo",[("en","Hallo")],"de"); only("ru",L,{},"مرحبا",[("ru","مرحبا")],"ar"); only("kk",L,{},"Білім hello",[("kk","Білім hello")])
print("failed",bad)
