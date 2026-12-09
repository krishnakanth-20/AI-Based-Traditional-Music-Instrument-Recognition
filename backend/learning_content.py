"""Editorial lesson text and its educational references."""

MET = ("The Met · Musical Instruments of the Indian Subcontinent",
       "https://www.metmuseum.org/essays/musical-instruments-of-the-indian-subcontinent")
CBSE = ("CBSE · Music in India", "https://www.cbse.gov.in/cbsenew/ebooks/Module_9.pdf")
CCRT = ("CCRT · Indian classical instrument disciplines",
        "https://ccrtindia.gov.in/wp-content/uploads/2024/02/Annexure-A-SYA-Scheme.pdf")
PUSTAKA = ("Pustakālaya · Musical Instruments",
           "https://pustakalaya-org.github.io/vol09_sangita_natya/chapter10_instruments.html")
NI = ("Native Instruments · Spotlight Collection India manual",
      "https://docs.native-instruments.com/pdf-guides/spotlight_collection/India_Manual_English_17_01_24.pdf")

# Each language row contains the name, region, description, technique, and traditions.
LESSONS = {
    "sitar": ("strings", [MET, CBSE], {
        "en": ("Sitar", "Northern Indian subcontinent", "A long-necked lute with raised frets, a resonating gourd and metal strings. Sympathetic strings add a shimmering resonance.", "Pluck the strings with a wire mizrab worn on the index finger. Pull a string sideways over a fret to glide between pitches.", "Hindustani classical raga performance."),
        "ta": ("சித்தார்", "இந்தியத் துணைக்கண்டத்தின் வடபகுதி", "நீண்ட கழுத்து, உயர்ந்த மெட்டுகள், சுரைக்காய் ஒலிக்கூடு, உலோக நரம்புகள் கொண்ட தந்திக் கருவி. துணை நரம்புகள் ஒத்ததிர்வைச் சேர்க்கின்றன.", "ஆள்காட்டி விரலில் அணியும் மிஸ்ராப் என்னும் கம்பி மீட்டியால் நரம்புகளை மீட்டுவர். மெட்டின் மீது நரம்பைப் பக்கவாட்டில் இழுத்துச் சுரங்களுக்கு இடையே நகருவர்.", "இந்துஸ்தானி செவ்வியல் ராக இசை."),
        "hi": ("सितार", "भारतीय उपमहाद्वीप का उत्तरी भाग", "लंबी गर्दन, उभरे हुए पर्दों, तुंबे और धातु के तारों वाला वाद्य। तरब के तार अनुनाद बढ़ाते हैं।", "तर्जनी पर पहने मिज़राब से तार छेड़ते हैं। पर्दे पर तार को बगल में खींचकर स्वरों के बीच मींड लेते हैं।", "हिंदुस्तानी शास्त्रीय राग संगीत।"),
    }),
    "tabla": ("percussion", [MET, CBSE], {
        "en": ("Tabla", "Northern Indian subcontinent", "A pair of upright hand drums. The smaller wooden dayan carries the higher pitch, while the larger bayan produces bass sounds.", "Use fingertips and palms for distinct strokes. Press the bass head with part of the hand while striking it to bend its pitch.", "Hindustani classical accompaniment, solo tabla and lighter genres."),
        "ta": ("தபேலா", "இந்தியத் துணைக்கண்டத்தின் வடபகுதி", "நிமிர்ந்து வைக்கப்படும் இரண்டு கைத்தாளக் கருவிகள். சிறிய மர தயான் உயர்ந்த சுரத்தையும் பெரிய பயான் தாழ்ந்த ஒலியையும் தருகிறது.", "விரல் நுனிகளாலும் உள்ளங்கைகளாலும் வெவ்வேறு அடிகளை வாசிப்பர். பெரிய கருவியின் தோலை அழுத்திக்கொண்டே அடித்துச் சுரத்தை மாற்றுவர்.", "இந்துஸ்தானி இசைப் பக்கவாத்தியம், தனி வாசிப்பு மற்றும் மெல்லிசை."),
        "hi": ("तबला", "भारतीय उपमहाद्वीप का उत्तरी भाग", "सीधे रखे जाने वाले दो हाथ के ढोल। लकड़ी का छोटा दायाँ ऊँची ध्वनि और बड़ा बायाँ गहरी ध्वनि देता है।", "उँगलियों और हथेलियों से अलग-अलग बोल बजाते हैं। बाएँ की झिल्ली पर दबाव बदलकर उसका स्वर मोड़ा जा सकता है।", "हिंदुस्तानी संगीत की संगत, तबला एकल और सुगम संगीत।"),
    }),
    "veena": ("strings", [PUSTAKA, CBSE], {
        "en": ("Veena", "Southern India, including Thanjavur in Tamil Nadu", "This lesson covers the Saraswati veena, a fretted lute with a large wooden resonator, melody strings and side strings.", "Rest the instrument across the lap, pluck with the right hand and use the left hand for slides and ornaments along the frets.", "Carnatic music, especially solo raga and composition performance."),
        "ta": ("வீணை", "தென்னிந்தியா, குறிப்பாகத் தமிழ்நாட்டின் தஞ்சாவூர்", "இங்கு சரஸ்வதி வீணையைப் பார்க்கிறோம். இதில் மெட்டுகள், பெரிய மர ஒலிக்கூடு, முதன்மை நரம்புகள் மற்றும் பக்க நரம்புகள் உள்ளன.", "கருவியை மடியில் வைத்துக் கொண்டு வலக்கையால் மீட்டுவர். இடக்கையால் மெட்டுகளின் மீது சுரங்களை நெகிழ்த்திக் கமகங்களை வாசிப்பர்.", "கர்நாடக இசை, குறிப்பாகத் தனி ராக வாசிப்பும் கீர்த்தனைகளும்."),
        "hi": ("वीणा", "दक्षिण भारत, विशेषकर तमिलनाडु का तंजावुर", "यह पाठ सरस्वती वीणा पर है। इसमें पर्दे, लकड़ी का बड़ा अनुनादक, मुख्य तार और बगल के तार होते हैं।", "वाद्य को गोद में टिकाकर दाहिने हाथ से तार छेड़ते हैं। बाएँ हाथ से पर्दों पर स्वर खिसकाकर गमक बजाते हैं।", "कर्नाटक संगीत, विशेषकर एकल राग और रचना वादन।"),
    }),
    "sarod": ("strings", [MET, PUSTAKA], {
        "en": ("Sarod", "North India, with historical links to the rabab", "A plucked lute with a smooth, fretless metal fingerboard and a skin-covered resonator. Sympathetic strings enrich the sound.", "Pluck with a plectrum and stop the strings with the left-hand fingernails to create smooth pitch slides.", "Hindustani classical instrumental raga performance."),
        "ta": ("சரோத்", "வட இந்தியா, ரபாப் கருவியுடன் வரலாற்றுத் தொடர்பு", "மெட்டுகள் இல்லாத மென்மையான உலோக விரற்பலகையும் தோல் போர்த்திய ஒலிக்கூடும் கொண்ட தந்திக் கருவி. துணை நரம்புகள் ஒலியை வளப்படுத்துகின்றன.", "மீட்டியால் நரம்புகளை மீட்டி, இடக்கை நகங்களால் நரம்பை அழுத்திச் சுரங்களுக்கு இடையே மென்மையாக நகருவர்.", "இந்துஸ்தானி செவ்வியல் ராக வாசிப்பு."),
        "hi": ("सरोद", "उत्तर भारत, रबाब से ऐतिहासिक संबंध", "चिकनी, बिना पर्दों की धातु की पट्टी और चमड़े से ढका अनुनादक। तरब के तार ध्वनि को समृद्ध करते हैं।", "जवा से तार छेड़ते हैं और बाएँ हाथ के नाखूनों से उन्हें दबाकर सहज मींड बजाते हैं।", "हिंदुस्तानी शास्त्रीय राग वादन।"),
    }),
    "bansuri": ("wind", [NI, CBSE], {
        "en": ("Bansuri", "Indian subcontinent, especially northern India in this tradition", "A side-blown flute usually made from a hollow bamboo tube with an embouchure hole and finger holes.", "Blow across the edge of the mouth hole. Cover or partly uncover the finger holes and vary breath pressure to shape the notes.", "Hindustani classical and folk music."),
        "ta": ("பான்சுரி", "இந்தியத் துணைக்கண்டம், இம்மரபில் குறிப்பாக வட இந்தியா", "வாய்த் துளையும் விரல் துளைகளும் உள்ள மூங்கில் குழாயால் பொதுவாகச் செய்யப்படும் பக்கவாட்டுப் புல்லாங்குழல்.", "வாய்த் துளையின் விளிம்பில் காற்றை ஊதுவர். விரல் துளைகளை முழுமையாகவோ பகுதியாகவோ மூடிக் காற்றழுத்தத்தை மாற்றிச் சுரங்களை உருவாக்குவர்.", "இந்துஸ்தானி செவ்வியல் இசையும் நாட்டுப்புற இசையும்."),
        "hi": ("बाँसुरी", "भारतीय उपमहाद्वीप, इस परंपरा में विशेषकर उत्तर भारत", "आमतौर पर खोखले बाँस की बनी, बगल से फूँककर बजाई जाने वाली बाँसुरी। इसमें फूँकने और उँगलियाँ रखने के छेद होते हैं।", "मुख-छेद के किनारे पर फूँकते हैं। छेद पूरे या आंशिक रूप से ढककर और साँस का दबाव बदलकर स्वर सँवारते हैं।", "हिंदुस्तानी शास्त्रीय और लोक संगीत।"),
    }),
    "mridangam": ("percussion", [CBSE, CCRT, PUSTAKA], {
        "en": ("Mridangam", "Southern India", "A double-headed barrel drum with differently sized heads and distinct treble and bass tones.", "Lay it horizontally and strike both heads with the fingers and palms, combining resonant and muted strokes.", "Carnatic concert accompaniment, percussion solos and dance."),
        "ta": ("மிருதங்கம்", "தென்னிந்தியா", "வெவ்வேறு அளவிலான இரு தோல் முகங்களைக் கொண்ட பீப்பாய் வடிவத் தாளக் கருவி. இரு முகங்களும் உயர்ந்த மற்றும் தாழ்ந்த ஒலிகளைத் தருகின்றன.", "கருவியை கிடைமட்டமாக வைத்து விரல்களாலும் உள்ளங்கைகளாலும் இரு முகங்களிலும் திறந்த மற்றும் அடக்கிய அடிகளை வாசிப்பர்.", "கர்நாடகக் கச்சேரிப் பக்கவாத்தியம், தனி ஆவர்த்தனம் மற்றும் நடனம்."),
        "hi": ("मृदंगम", "दक्षिण भारत", "पीपे के आकार का दोमुखी ढोल। दोनों झिल्लियों के आकार अलग हैं और वे ऊँची व गहरी ध्वनियाँ देती हैं।", "वाद्य को क्षैतिज रखकर उँगलियों और हथेलियों से दोनों झिल्लियों पर खुले और दबे हुए बोल बजाते हैं।", "कर्नाटक संगीत की संगत, तालवाद्य एकल और नृत्य।"),
    }),
    "harmonium": ("keyboard", [NI, PUSTAKA, CBSE], {
        "en": ("Harmonium", "European reed-organ ancestry, adapted in South Asia", "A portable keyboard free-reed instrument. Air from hand-operated bellows passes through reeds when keys are pressed.", "Work the bellows with one hand and play notes on the keyboard with the other, maintaining airflow through sustained phrases.", "Vocal accompaniment in Hindustani, devotional and South Asian light music."),
        "ta": ("ஹார்மோனியம்", "ஐரோப்பிய ரீட் ஆர்கனிலிருந்து தெற்காசியாவில் மாற்றம் பெற்றது", "எடுத்துச் செல்லக்கூடிய விசைப்பலகைக் கருவி. விசைகளை அழுத்தும்போது கையால் இயக்கப்படும் துருத்தியின் காற்று உலோக நாக்குகள் வழியாகச் செல்கிறது.", "ஒரு கையால் துருத்தியை இயக்கி, மறு கையால் விசைகளை வாசிப்பர். நீண்ட சுரங்களில் காற்றோட்டத்தைத் தொடர்வர்.", "இந்துஸ்தானி வாய்ப்பாட்டு, பக்தி இசை மற்றும் தெற்காசிய மெல்லிசைக்குப் பக்கவாத்தியம்."),
        "hi": ("हारमोनियम", "यूरोपीय रीड ऑर्गन से विकसित दक्षिण एशियाई रूप", "ले जाने योग्य कुंजी वाला मुक्त-रीड वाद्य। कुंजियाँ दबाने पर हाथ की धौंकनी से आई हवा रीडों से गुज़रती है।", "एक हाथ से धौंकनी चलाते हैं और दूसरे से कुंजियाँ बजाते हैं। लंबे स्वरों के लिए हवा का प्रवाह बनाए रखते हैं।", "हिंदुस्तानी गायन, भक्ति और दक्षिण एशियाई सुगम संगीत की संगत।"),
    }),
    "tanpura": ("strings", [MET, PUSTAKA], {
        "en": ("Tanpura", "Indian subcontinent, with northern and southern forms", "A long-necked, fretless drone lute. Its open strings supply a sustained reference pitch for the performers.", "Pluck the open strings in a repeating sequence so the notes overlap and sustain a continuous drone.", "Drone accompaniment in Hindustani and Carnatic music."),
        "ta": ("தம்புரா", "இந்தியத் துணைக்கண்டம், வட மற்றும் தென் வடிவங்களுடன்", "நீண்ட கழுத்தும் மெட்டுகள் இல்லாத அமைப்பும் கொண்ட சுருதிக் கருவி. திறந்த நரம்புகள் கலைஞர்களுக்குத் தொடர்ச்சியான சுருதி ஆதாரத்தைத் தருகின்றன.", "திறந்த நரம்புகளை ஒரே வரிசையில் மீண்டும் மீண்டும் மீட்டுவர். ஒலிகள் ஒன்றோடொன்று கலந்து சுருதியைத் தொடரச் செய்கின்றன.", "இந்துஸ்தானி, கர்நாடக இசைகளில் சுருதிப் பக்கவாத்தியம்."),
        "hi": ("तानपुरा", "भारतीय उपमहाद्वीप, उत्तरी और दक्षिणी रूप", "लंबी गर्दन वाला बिना पर्दों का तंत्री वाद्य। इसके खुले तार कलाकारों को लगातार आधार स्वर देते हैं।", "खुले तारों को क्रम से बार-बार छेड़ते हैं, ताकि उनकी गूँज मिलकर निरंतर स्वर-आधार बनाए।", "हिंदुस्तानी और कर्नाटक संगीत में स्वर-आधार की संगत।"),
    }),
    "nadaswaram": ("wind", [PUSTAKA, CCRT], {
        "en": ("Nadaswaram", "Southern India, strongly associated with Tamil Nadu", "A long double-reed wind instrument with a flared bell and a penetrating sound suited to outdoor processions.", "Blow through the double reed and use the finger holes to shape notes and ornaments. It is often paired with the tavil drum.", "Carnatic repertoire, temple processions, festivals and weddings."),
        "ta": ("நாதஸ்வரம்", "தென்னிந்தியா, குறிப்பாகத் தமிழ்நாடு", "விரிந்த கீழ்முனையும் இரட்டைச் சீவாளியும் கொண்ட நீண்ட ஊதுகருவி. அதன் வலுவான ஒலி வெளிப்புற ஊர்வலங்களுக்கும் ஏற்றது.", "இரட்டைச் சீவாளி வழியாக ஊதி விரல் துளைகளால் சுரங்களையும் கமகங்களையும் உருவாக்குவர். தவிலுடன் சேர்ந்து வாசிப்பது வழக்கம்.", "கர்நாடக இசை, கோயில் ஊர்வலங்கள், திருவிழாக்கள் மற்றும் திருமணங்கள்."),
        "hi": ("नादस्वरम", "दक्षिण भारत, विशेष रूप से तमिलनाडु", "फैले हुए सिरे वाला लंबा दोहरी रीड का वाद्य। इसकी तेज़, पैनी ध्वनि खुले स्थानों में दूर तक पहुँचती है।", "दोहरी रीड में फूँकते हैं और उँगलियों के छेदों से स्वर व अलंकार बनाते हैं। तविल की संगत प्रचलित है।", "कर्नाटक संगीत, मंदिर यात्राएँ, उत्सव और विवाह।"),
    }),
    "shehnai": ("wind", [MET, PUSTAKA, CCRT], {
        "en": ("Shehnai", "North India and Nepal", "A double-reed wind instrument with a tapering bore and flared bell. Its bright tone carries well in ceremonial settings.", "Blow through the reed and cover the finger holes to choose pitches, shaping the tone with breath and embouchure.", "North Indian wedding and ceremonial music and Hindustani concerts."),
        "ta": ("ஷெஹ்னாய்", "வட இந்தியா மற்றும் நேபாளம்", "விரியும் உட்குழலும் அகன்ற கீழ்முனையும் கொண்ட இரட்டை நாணல் ஊதுகருவி. நிகழ்ச்சிகளில் அதன் தெளிவான ஒலி தூரம் கேட்கும்.", "நாணல் வழியாக ஊதி விரல் துளைகளை மூடிச் சுரங்களைத் தேர்ந்தெடுப்பர். மூச்சாலும் உதட்டின் பிடிப்பாலும் ஒலியை வடிவமைப்பர்.", "வட இந்தியத் திருமணங்கள், சடங்கு இசை மற்றும் இந்துஸ்தானிக் கச்சேரிகள்."),
        "hi": ("शहनाई", "उत्तर भारत और नेपाल", "फैलती नली और चौड़े सिरे वाला दोहरी रीड का वाद्य। इसकी उजली ध्वनि समारोहों में दूर तक सुनाई देती है।", "रीड में फूँककर उँगलियों से छेद ढकते हैं। साँस और होंठों की पकड़ से स्वर का रंग बदलते हैं।", "उत्तर भारतीय विवाह, मांगलिक समारोह और हिंदुस्तानी संगीत समारोह।"),
    }),
    "santoor": ("strings", [PUSTAKA, CCRT, CBSE], {
        "en": ("Santoor", "Kashmir in the Indian tradition", "A trapezoidal hammered dulcimer. Many strings run across bridges on top of a shallow wooden soundbox.", "Strike the strings lightly with a pair of small wooden mallets, alternating hands to articulate notes and patterns.", "Kashmiri Sufiana music and Hindustani classical concerts."),
        "ta": ("சந்தூர்", "இந்திய மரபில் காஷ்மீர்", "சரிவக வடிவ மர ஒலிப்பெட்டியின் மேல் பாலங்களைக் கடந்து பல நரம்புகள் செல்லும் அடித்து வாசிக்கும் தந்திக் கருவி.", "இரண்டு சிறிய மரக்குச்சிகளால் நரம்புகளை மெதுவாகத் தட்டுவர். இரு கைகளையும் மாறி மாறிப் பயன்படுத்திச் சுரங்களையும் தொடர்களையும் வாசிப்பர்.", "காஷ்மீரின் சூஃபியானா இசையும் இந்துஸ்தானி செவ்வியல் இசையும்."),
        "hi": ("संतूर", "भारतीय परंपरा में कश्मीर", "समलंब आकार का तार वाद्य। उथले लकड़ी के अनुनादक पर लगी घोड़ियों से होकर कई तार गुजरते हैं।", "दो छोटी लकड़ी की कलमों से तारों पर हल्की चोट करते हैं। दोनों हाथों को बारी-बारी चलाकर स्वर और लय बनाते हैं।", "कश्मीरी सूफ़ियाना संगीत और हिंदुस्तानी शास्त्रीय वादन।"),
    }),
    "violin": ("strings", [PUSTAKA, CCRT, CBSE], {
        "en": ("Violin", "European instrument widely adopted in South India", "A bowed instrument with four strings. In Carnatic practice it is commonly played seated, with the scroll supported near the foot.", "Draw the bow across the strings and stop them with the left hand. Slides and pitch ornaments help follow the nuances of a raga.", "Carnatic solo and vocal accompaniment, and some Hindustani performance."),
        "ta": ("வயலின்", "ஐரோப்பியக் கருவி, தென்னிந்தியாவில் பரவலாகத் தழுவப்பட்டது", "நான்கு நரம்புகளைக் கொண்ட வில்லிசைக் கருவி. கர்நாடக முறையில் அமர்ந்து, கருவியின் கழுத்து முனையைக் காலருகே தாங்கி வாசிப்பது வழக்கம்.", "நரம்புகளின் மீது வில்லை இழுத்து இடக்கை விரல்களால் சுரங்களை அமைப்பர். சுர நெகிழ்வும் கமகங்களும் ராக நுணுக்கங்களை வெளிப்படுத்துகின்றன.", "கர்நாடகத் தனி வாசிப்பும் வாய்ப்பாட்டுப் பக்கவாத்தியமும், சில இந்துஸ்தானி நிகழ்ச்சிகளும்."),
        "hi": ("वायलिन", "यूरोपीय वाद्य जिसे दक्षिण भारत में व्यापक रूप से अपनाया गया", "चार तारों वाला गज से बजाया जाने वाला वाद्य। कर्नाटक पद्धति में बैठकर इसका घुमावदार सिरा प्रायः पैर के पास टिकाते हैं।", "तारों पर गज चलाते हैं और बाएँ हाथ से स्वर बनाते हैं। मींड और गमक से राग की बारीकियाँ उभरती हैं।", "कर्नाटक एकल व गायन की संगत और कुछ हिंदुस्तानी प्रस्तुतियाँ।"),
    }),
}
