/* utilities.js — Language Preferences, Bottom Utilities (Hotels, Hospitals, Food Order with Ticket Auto-Fill & Confirmation, Settings),
   Journey Share & Railway Complaint (Tag/Email), and Multilingual Predefined Problem Support Chatbot */

const FOOD_MENU_ITEMS = [
  { id: 'thali', name: 'Deluxe Veg Rail Thali', stall: 'IRCTC Jan Ahaar Express', price: 140, prep: '15 min', veg: true },
  { id: 'biryani', name: 'Hyderabadi Veg Dum Biryani + Raita', stall: 'Biryani Junction Stall #4', price: 165, prep: '15 min', veg: true },
  { id: 'masala-dosa', name: 'South Indian Masala Dosa & Sambar', stall: 'Udupi Express Platform Kitchen', price: 95, prep: '10 min', veg: true },
  { id: 'chai-samosa', name: '2x Hot Samosa + Masala Chai Flask', stall: 'Platform Chai Point', price: 60, prep: '5 min', veg: true },
  { id: 'paneer-combo', name: 'Paneer Butter Masala + 3 Butter Roti', stall: 'Sattvik Rail Kitchen', price: 185, prep: '20 min', veg: true },
  { id: 'water-snack', name: 'Rail Neer 1L + Sandwich Combo', stall: 'Quick Bite Kiosk', price: 75, prep: '5 min', veg: true },
];

const SUPPORT_FAQ_KB = [
  {
    id: 'delay_tdr',
    category: {
      en: 'Delay & Refund', hi: 'देरी और रिफंड', hinglish: 'Delay & Refund',
      bn: 'বিলম্ব ও রিফান্ড', ta: 'தாமதம் & பணத்தைத் திரும்பப் பெறுதல்', te: 'ఆలస్యం & రీఫండ్',
      mr: 'विलंब व परतावा', gu: 'વિલંબ અને રિફંડ', kn: 'ವಿಳಂಬ ಮತ್ತು ಮರುಪಾವತಿ',
      ml: 'വൈകലും റീഫണ്ടും', pa: 'ਦੇਰੀ ਅਤੇ ਰਿਫੰਡ', od: 'ବିଳମ୍ବ ଓ ରିଫଣ୍ଡ',
    },
    question: {
      en: 'My train is delayed by 3+ hours. Can I get a full refund (TDR)?',
      hi: 'मेरी ट्रेन 3 घंटे से अधिक लेट है। क्या मुझे पूरा रिफंड (TDR) मिलेगा?',
      hinglish: 'Meri train 3+ hours late hai. Kya full refund (TDR) milega?',
      bn: 'আমার ট্রেন ৩+ ঘণ্টা দেরি হয়েছে। আমি কি সম্পূর্ণ রিফান্ড (TDR) পাব?',
      ta: 'என் ரயில் 3+ மணி நேரம் தாமதமானது. முழு பணம் திரும்பப் பெற (TDR) முடியுமா?',
      te: 'నా రైలు 3+ గంటలు ఆలస్యమైంది. నాకు పూర్తి రీఫండ్ (TDR) వస్తుందా?',
      mr: 'माझी ट्रेन ३+ तास उशिराने धावत आहे. मला पूर्ण परतावा (TDR) मिळेल का?',
      gu: 'મારી ટ્રેન 3+ કલાક મોડી છે. શું મને સંપૂર્ણ રિફંડ (TDR) મળશે?',
      kn: 'ನನ್ನ ರೈಲು 3+ ಗಂಟೆ ತಡವಾಗಿದೆ. ನನಗೆ ಪೂರ್ಣ ಮರುಪಾವತಿ (TDR) ಸಿಗುತ್ತದೆಯೇ?',
      ml: 'എന്റെ ട്രെയിൻ 3+ മണിക്കൂർ വൈകി. എനിക്ക് മുഴുവൻ റീഫണ്ടും (TDR) ലഭിക്കുമോ?',
      pa: 'ਮੇਰੀ ਟ੍ਰੇਨ 3+ ਘੰਟੇ ਲੇਟ ਹੈ। ਕੀ ਮੈਨੂੰ ਪੂਰਾ ਰਿਫੰਡ (TDR) ਮਿਲੇਗਾ?',
      od: 'ମୋ ଟ୍ରେନ୍ ୩+ ଘଣ୍ଟା ବିଳମ୍ବ ହୋଇଛି। ମୁଁ ସମ୍ପୂର୍ଣ୍ଣ ରିଫଣ୍ଡ (TDR) ପାଇବି କି?',
    },
    answer: {
      en: 'Yes! If a train is delayed by more than 3 hours at your boarding station and you do not travel, file a TDR on IRCTC/UTS BEFORE the actual departure of the train for a full refund.',
      hi: 'हाँ! यदि आपकी ट्रेन बोर्डिंग स्टेशन पर 3 घंटे से अधिक लेट है और आप यात्रा नहीं करते हैं, तो ट्रेन के वास्तविक प्रस्थान से पहले IRCTC/UTS पर TDR फाइल करके पूरा रिफंड पा सकते हैं।',
      hinglish: 'Haan! Agar aapki train boarding station par 3+ hours late hai aur aap travel nahi karte, toh train ke actual departure se PEHLE IRCTC/UTS par TDR file karke full refund le sakte hain.',
      bn: 'হ্যাঁ! বোর্ডিং স্টেশনে ট্রেন ৩ ঘণ্টার বেশি দেরি হলে এবং আপনি ভ্রমণ না করলে ট্রেন ছাড়ার আগেই IRCTC/UTS-এ TDR ফাইল করে সম্পূর্ণ রিফান্ড পাবেন।',
      ta: 'ஆம்! உங்கள் ரயில் புறப்படும் நிலையத்தில் 3 மணி நேரத்திற்கு மேல் தாமதமாகி நீங்கள் பயணம் செய்யவில்லை எனில், ரயில் புறப்படுவதற்கு முன் IRCTC/UTS-இல் TDR தாக்கல் செய்து முழு பணத்தையும் பெறலாம்.',
      te: 'అవును! బోర్డింగ్ స్టేషన్‌లో రైలు 3 గంటల కంటే ఎక్కువ ఆలస్యమై మీరు ప్రయాణించకపోతే, రైలు బయలుదేరడానికి ముందే IRCTC/UTS లో TDR ఫైల్ చేసి పూర్తి రీఫండ్ పొందవచ్చు.',
      mr: 'होय! तुमच्या बोर्डिंग स्टेशनवर ट्रेन ३ तासांपेक्षा जास्त उशिरा असेल आणि तुम्ही प्रवास करत नसाल, तर ट्रेन सुटण्यापूर्वी IRCTC/UTS वर TDR दाखल करून पूर्ण परतावा मिळू शकतो.',
      gu: 'હા! જો તમારી ટ્રેન બોર્ડિંગ સ્ટેશન પર 3 કલાકથી વધુ મોડી હોય અને તમે મુસાફરી ન કરો, તો ટ્રેન ઉપડતા પહેલા IRCTC/UTS પર TDR ફાઇલ કરીને સંપૂર્ણ રિફંડ મેળવી શકો છો.',
      kn: 'ಹೌದು! ಬೋರ್ಡಿಂಗ್ ನಿಲ್ದಾಣದಲ್ಲಿ ರೈಲು 3 ಗಂಟೆಗಿಂತ ಹೆಚ್ಚು ತಡವಾಗಿದ್ದರೆ ಮತ್ತು ನೀವು ಪ್ರಯಾಣಿಸದಿದ್ದರೆ, ರೈಲು ಹೊರಡುವ ಮೊದಲು IRCTC/UTS ನಲ್ಲಿ TDR ಸಲ್ಲಿಸಿ ಪೂರ್ಣ ಮರುಪಾವತಿ ಪಡೆಯಬಹುದು.',
      ml: 'അതെ! ബോർഡിംഗ് സ്റ്റേഷനിൽ ട്രെയിൻ 3 മണിക്കൂറിലധികം വൈകുകയും നിങ്ങൾ യാത്ര ചെയ്യാതിരിക്കുകയും ചെയ്താൽ, ട്രെയിൻ പുറപ്പെടുന്നതിന് മുമ്പ് IRCTC/UTS-ൽ TDR ഫയൽ ചെയ്ത് മുഴുവൻ റീഫണ്ടും നേടാം.',
      pa: 'ਹਾਂ! ਜੇਕਰ ਤੁਹਾਡੀ ਟ੍ਰੇਨ ਬੋਰਡਿੰਗ ਸਟੇਸ਼ਨ \'ਤੇ 3 ਘੰਟੇ ਤੋਂ ਵੱਧ ਲੇਟ ਹੈ ਅਤੇ ਤੁਸੀਂ ਯਾਤਰਾ ਨਹੀਂ ਕਰਦੇ, ਤਾਂ ਟ੍ਰੇਨ ਚੱਲਣ ਤੋਂ ਪਹਿਲਾਂ IRCTC/UTS \'ਤੇ TDR ਫਾਈਲ ਕਰਕੇ ਪੂਰਾ ਰਿਫੰਡ ਲੈ ਸਕਦੇ ਹੋ।',
      od: 'ହଁ! ବୋର୍ଡିଂ ଷ୍ଟେସନରେ ଟ୍ରେନ୍ ୩ ଘଣ୍ଟାରୁ ଅଧିକ ବିଳମ୍ବ ହେଲେ ଏବଂ ଆପଣ ଯାତ୍ରା ନକଲେ, ଟ୍ରେନ୍ ଛାଡ଼ିବା ପୂର୍ବରୁ IRCTC/UTS ରେ TDR ଦାଖଲ କରି ସମ୍ପୂର୍ଣ୍ଣ ରିଫଣ୍ଡ ପାଇପାରିବେ।',
    },
    actions: [
      { label: 'File TDR / Complaint Email', fn: "openShareComplaintModal('delay')" },
      { label: 'Dial RailMadad 139', href: 'tel:139' },
    ],
  },
  {
    id: 'medical',
    category: {
      en: 'Medical', hi: 'मेडिकल सहायता', hinglish: 'Medical Help',
      bn: 'চিকিৎসা সহায়তা', ta: 'மருத்துவ உதவி', te: 'వైద్య సహాయం',
      mr: 'वैद्यकीय मदत', gu: 'તબીબી સહાય', kn: 'ವೈದ್ಯಕೀಯ ನೆರವು',
      ml: 'മെഡിക്കൽ സഹായം', pa: 'ਮੈਡੀਕਲ ਸਹਾਇਤਾ', od: 'ଚିକିତ୍ସା ସହାୟତା',
    },
    question: {
      en: 'Medical emergency onboard — how do I get a doctor or ambulance?',
      hi: 'ट्रेन में मेडिकल इमरजेंसी है — डॉक्टर या एम्बुलेंस कैसे बुलाएं?',
      hinglish: 'Train mein medical emergency hai — doctor ya ambulance kaise bulayein?',
      bn: 'ট্রেনে মেডিকেল ইমার্জেন্সি — ডাক্তার বা অ্যাম্বুলেন্স কীভাবে পাব?',
      ta: 'ரயிலில் மருத்துவ அவசரம் — மருத்துவர் அல்லது ஆம்புலன்ஸ் எப்படி பெறுவது?',
      te: 'రైలులో మెడికల్ ఎమర్జెన్సీ — డాక్టర్ లేదా అంబులెన్స్ ఎలా పొందాలి?',
      mr: 'ट्रेनमध्ये वैद्यकीय आणीबाणी — डॉक्टर किंवा रुग्णवाहिका कशी बोलवावी?',
      gu: 'ટ્રેનમાં મેડિકલ ઈમરજન્સી — ડોક્ટર કે એમ્બ્યુલન્સ કેવી રીતે બોલાવવી?',
      kn: 'ರೈಲಿನಲ್ಲಿ ವೈದ್ಯಕೀಯ ತುರ್ತುಸ್ಥಿತಿ — ವೈದ್ಯರು ಅಥವಾ ಆಂಬ್ಯುಲೆನ್ಸ್ ಪಡೆಯುವುದು ಹೇಗೆ?',
      ml: 'ട്രെയിനിൽ മെഡിക്കൽ എമർജൻസി — ഡോക്ടറെയോ ആംബുലൻസിനെയോ എങ്ങനെ വിളിക്കാം?',
      pa: 'ਟ੍ਰੇਨ ਵਿੱਚ ਮੈਡੀਕਲ ਐਮਰਜੈਂਸੀ — ਡਾਕਟਰ ਜਾਂ ਐਂਬੂਲੈਂਸ ਕਿਵੇਂ ਬੁਲਾਈਏ?',
      od: 'ଟ୍ରେନରେ ମେଡିକାଲ ଜରୁରୀକାଳୀନ ପରିସ୍ଥିତି — ଡାକ୍ତର ବା ଆମ୍ବୁଲାନ୍ସ କିପରି ଡାକିବେ?',
    },
    answer: {
      en: 'Call Railway Helpline 139 (or 108) immediately and inform the TTE or Guard. Railways arranges onboard first aid or a doctor/ambulance at the next halting station. You can also tag @RailwaySeva with your Train #, Coach, and Seat.',
      hi: 'तुरंत रेलवे हेल्पलाइन 139 (या 108) पर कॉल करें और TTE या ट्रेन गार्ड को सूचित करें। अगले स्टॉप पर डॉक्टर/एम्बुलेंस की व्यवस्था की जाती है।',
      hinglish: 'Turant Railway Helpline 139 (ya 108) par call karein aur TTE ya Guard ko batayein. Agle station par doctor/ambulance arrange ki jati hai.',
      bn: 'অবিলম্বে রেলওয়ে হেল্পলাইন ১৩৯ (বা ১০৮)-এ কল করুন এবং TTE বা গার্ডকে জানান। পরবর্তী স্টেশনে ডাক্তার ও অ্যাম্বুলেন্সের ব্যবস্থা করা হবে।',
      ta: 'உடனடியாக ரயில்வே உதவி எண் 139 (அல்லது 108) அழைத்து TTE அல்லது கார்டுக்குத் தெரிவிக்கவும். அடுத்த நிறுத்தத்தில் மருத்துவர்/ஆம்புலன்ஸ் ஏற்பாடு செய்யப்படும்.',
      te: 'వెంటనే రైల్వే హెల్ప్‌లైన్ 139 (లేదా 108) కు కాల్ చేసి TTE లేదా గార్డ్‌కు తెలియజేయండి. తదుపరి స్టేషన్‌లో డాక్టర్/అంబులెన్స్ ఏర్పాటు చేస్తారు.',
      mr: 'त्वरित रेल्वे हेल्पलाइन १३९ (किंवा १०८) वर कॉल करा आणि TTE किंवा गार्डला कळवा. पुढील थांब्यावर डॉक्टर/रुग्णवाहिकेची सोय केली जाते.',
      gu: 'તાત્કાલિક રેલવે હેલ્પલાઇન 139 (અથવા 108) પર કોલ કરો અને TTE કે ગાર્ડને જાણ કરો. આગામી સ્ટેશન પર ડોક્ટર/એમ્બ્યુલન્સની વ્યવસ્થા કરવામાં આવે છે.',
      kn: 'ತಕ್ಷಣ ರೈಲ್ವೆ ಸಹಾಯವಾಣಿ 139 (ಅಥವಾ 108) ಗೆ ಕರೆ ಮಾಡಿ ಮತ್ತು TTE ಅಥವಾ ಗಾರ್ಡ್‌ಗೆ ತಿಳಿಸಿ. ಮುಂದಿನ ನಿಲ್ದಾಣದಲ್ಲಿ ವೈದ್ಯರು/ಆಂಬ್ಯುಲೆನ್ಸ್ ವ್ಯವಸ್ಥೆ ಮಾಡಲಾಗುತ್ತದೆ.',
      ml: 'ഉടൻ റെയിൽവേ ഹെൽപ്പ്‌ലൈൻ 139 (അല്ലെങ്കിൽ 108) വിളിച്ച് TTE-യെയോ ഗാർഡിനെയോ അറിയിക്കുക. അടുത്ത സ്റ്റേഷനിൽ ഡോക്ടറുടെയും ആംബുലൻസിന്റെയും സേവനം ലഭിക്കും.',
      pa: 'ਤੁਰੰਤ ਰੇਲਵੇ ਹੈਲਪਲਾਈਨ 139 (ਜਾਂ 108) \'ਤੇ ਕਾਲ ਕਰੋ ਅਤੇ TTE ਜਾਂ ਗਾਰਡ ਨੂੰ ਦੱਸੋ। ਅਗਲੇ ਸਟੇਸ਼ਨ \'ਤੇ ਡਾਕਟਰ/ਐਂਬੂਲੈਂਸ ਦਾ ਪ੍ਰਬੰਧ ਕੀਤਾ ਜਾਂਦਾ ਹੈ।',
      od: 'ତୁରନ୍ତ ରେଳବାଇ ହେଲ୍ପଲାଇନ୍ ୧୩୯ (କିମ୍ବା ୧୦୮) କୁ କଲ୍ କରନ୍ତୁ ଏବଂ TTE କିମ୍ବା ଗାର୍ଡଙ୍କୁ ଜଣାନ୍ତୁ। ପରବର୍ତ୍ତୀ ଷ୍ଟେସନରେ ଡାକ୍ତର/ଆମ୍ବୁଲାନ୍ସ ବ୍ୟବସ୍ଥା କରାଯିବ।',
    },
    actions: [
      { label: 'Find Nearest Hospital', fn: "openUtilityModal('hospital')" },
      { label: 'Tag @RailwaySeva / Email', fn: "openShareComplaintModal('medical')" },
    ],
  },
  {
    id: 'coach_ac',
    category: {
      en: 'Coach / AC / Cleanliness', hi: 'कोच / एसी / सफाई', hinglish: 'Coach / AC / Safai',
      bn: 'কোচ / এসি / পরিচ্ছন্নতা', ta: 'பெட்டி / ஏசி / தூய்மை', te: 'కోచ్ / ఏసీ / శుభ్రత',
      mr: 'कोच / एसी / स्वच्छता', gu: 'કોચ / એસી / સ્વચ્છતા', kn: 'ಬೋಗಿ / ಎಸಿ / ಸ್ವಚ್ಛತೆ',
      ml: 'കോച്ച് / എസി / ശുചിത്വം', pa: 'ਕੋਚ / ਏਸੀ / ਸਫਾਈ', od: 'କୋଚ୍ / ଏସି / ସ୍ୱଚ୍ଛତା',
    },
    question: {
      en: 'AC not working, water empty, or dirty coach/washroom?',
      hi: 'AC काम नहीं कर रहा, पानी खत्म है, या कोच/वॉशरूम गंदा है?',
      hinglish: 'AC kaam nahi kar raha, paani khatam hai, ya coach/washroom ganda hai?',
      bn: 'এসি কাজ করছে না, জল শেষ বা কোচ/ওয়াশরুম নোংরা?',
      ta: 'ஏசி வேலை செய்யவில்லையா, தண்ணீர் இல்லையா அல்லது கழிப்பறை அழுக்காக உள்ளதா?',
      te: 'ఏసీ పనిచేయడం లేదా, నీరు అయిపోయిందా లేదా కోచ్/వాష్‌రూమ్ అపరిశుభ్రంగా ఉందా?',
      mr: 'AC बंद आहे, पाणी संपले आहे किंवा कोच/वॉशरूम अस्वच्छ आहे का?',
      gu: 'AC કામ કરતું નથી, પાણી ખૂટી ગયું છે કે કોચ/વોશરૂમ ગંદો છે?',
      kn: 'AC ಕೆಲಸ ಮಾಡುತ್ತಿಲ್ಲವೇ, ನೀರು ಖಾಲಿಯಾಗಿದೆಯೇ ಅಥವಾ ಬೋಗಿ ಅಶುದ್ಧವಾಗಿದೆಯೇ?',
      ml: 'എസി പ്രവർത്തിക്കുന്നില്ലേ, വെള്ളമില്ലേ, അതോ കോച്ച് വൃത്തിഹീനമാണോ?',
      pa: 'AC ਕੰਮ ਨਹੀਂ ਕਰ ਰਿਹਾ, ਪਾਣੀ ਖਤਮ ਹੈ ਜਾਂ ਕੋਚ/ਵਾਸ਼ਰੂਮ ਗੰਦਾ ਹੈ?',
      od: 'AC କାମ କରୁନାହିଁ, ପାଣି ସରିଯାଇଛି କିମ୍ବା କୋଚ୍/ୱାଶରୁମ୍ ଅପରିଷ୍କାର ଅଛି କି?',
    },
    answer: {
      en: 'Dial 139, tag @RailwaySeva / @RailMinIndia with your PNR, Train #, Coach & Seat, or send an official grievance email. Onboard Clean Train staff typically resolve it at the next major halt.',
      hi: '139 पर कॉल करें या @RailwaySeva / @RailMinIndia को PNR, ट्रेन नंबर, कोच और सीट के साथ टैग या ईमेल करें। अगले मुख्य स्टेशन पर सफाई/तकनीकी स्टाफ समाधान करेगा।',
      hinglish: '139 dial karein ya @RailwaySeva / @RailMinIndia ko apna PNR, Train #, Coach & Seat tag ya email karein. Agle major halt par staff resolve karega.',
      bn: '১৩৯-এ কল করুন অথবা PNR, ট্রেন নম্বর, কোচ ও সিট উল্লেখ করে @RailwaySeva-কে ট্যাগ বা ইমেল করুন। পরবর্তী বড় স্টেশনে কর্মীরা সমাধান করবে।',
      ta: '139-க்கு அழைக்கவும் அல்லது உங்கள் PNR, ரயில் எண், பெட்டி மற்றும் இருக்கை எண்ணுடன் @RailwaySeva-வைக் குறிப்பிடவும். அடுத்த முக்கிய நிறுத்தத்தில் ஊழியர்கள் சரிசெய்வார்கள்.',
      te: '139కు డయల్ చేయండి లేదా మీ PNR, రైలు నంబర్, కోచ్ & సీటుతో @RailwaySeva కు ట్యాగ్ లేదా ఇమెయిల్ చేయండి. తదుపరి ప్రధాన స్టేషన్‌లో సిబ్బంది పరిష్కరిస్తారు.',
      mr: '१३९ वर कॉल करा किंवा तुमचा PNR, ट्रेन क्रमांक, कोच व सीटसह @RailwaySeva ला टॅग किंवा ईमेल करा. पुढील मोठ्या स्थानकावर कर्मचारी समस्या सोडवतील.',
      gu: '139 ડાયલ કરો અથવા તમારા PNR, ટ્રેન નંબર, કોચ અને સીટ સાથે @RailwaySeva ને ટેગ કે ઈમેલ કરો. આગામી મુખ્ય સ્ટેશન પર સ્ટાફ ઉકેલ લાવશે.',
      kn: '139 ಗೆ ಕರೆ ಮಾಡಿ ಅಥವಾ ನಿಮ್ಮ PNR, ರೈಲು ಸಂಖ್ಯೆ, ಬೋಗಿ ಮತ್ತು ಸೀಟ್ ವಿವರಗಳೊಂದಿಗೆ @RailwaySeva ಗೆ ಟ್ಯಾಗ್ ಅಥವಾ ಇಮೇಲ್ ಮಾಡಿ. ಮುಂದಿನ ಪ್ರಮುಖ ನಿಲ್ದಾಣದಲ್ಲಿ ಸಿಬ್ಬಂದಿ ಸರಿಪಡಿಸುತ್ತಾರೆ.',
      ml: '139-ൽ വിളിക്കുക അല്ലെങ്കിൽ PNR, ട്രെയിൻ നമ്പർ, കോച്ച്, സീറ്റ് എന്നിവ സഹിതം @RailwaySeva-യെ ടാഗ് ചെയ്യുക. അടുത്ത പ്രധാന സ്റ്റേഷനിൽ പരിഹാരം ലഭിക്കും.',
      pa: '139 ਡਾਇਲ ਕਰੋ ਜਾਂ ਆਪਣੇ PNR, ਟ੍ਰੇਨ ਨੰਬਰ, ਕੋਚ ਅਤੇ ਸੀਟ ਨਾਲ @RailwaySeva ਨੂੰ ਟੈਗ ਜਾਂ ਈਮੇਲ ਕਰੋ। ਅਗਲੇ ਵੱਡੇ ਸਟੇਸ਼ਨ \'ਤੇ ਸਟਾਫ ਹੱਲ ਕਰੇਗਾ।',
      od: '୧୩୯ ଡାଏଲ୍ କରନ୍ତୁ କିମ୍ବା ଆପଣଙ୍କ PNR, ଟ୍ରେନ୍ ନମ୍ବର, କୋଚ୍ ଓ ସିଟ୍ ସହ @RailwaySeva କୁ ଟ୍ୟାଗ୍ କିମ୍ବା ଇମେଲ୍ କରନ୍ତୁ। ପରବର୍ତ୍ତୀ ପ୍ରମୁଖ ଷ୍ଟେସନରେ କର୍ମଚାରୀ ସମାଧାନ କରିବେ।',
    },
    actions: [
      { label: 'Send Coach Complaint / Tag', fn: "openShareComplaintModal('cleanliness')" },
    ],
  },
  {
    id: 'food_overcharge',
    category: {
      en: 'Food / Catering', hi: 'खाना / ओवरचार्जिंग', hinglish: 'Food / Catering',
      bn: 'খাবার ও ক্যাটারিং', ta: 'உணவு / அதிக கட்டணம்', te: 'ఆహారం / ఓవర్‌ఛార్జ్',
      mr: 'जेवण / जादा दर', gu: 'ખોરાક / વધુ ભાવ', kn: 'ಆಹಾರ / ಹೆಚ್ಚುವರಿ ದರ',
      ml: 'ഭക്ഷണം / അമിത വില', pa: 'ਭੋਜਨ / ਵੱਧ ਪੈਸੇ', od: 'ଖାଦ୍ୟ / ଅଧିକ ଦର',
    },
    question: {
      en: 'Vendor overcharging or food quality issue?',
      hi: 'वेंडर ज्यादा पैसे ले रहा है या खाने की गुणवत्ता खराब है?',
      hinglish: 'Vendor overcharging kar raha hai ya khane ki quality kharab hai?',
      bn: 'বিক্রেতা বেশি দাম নিচ্ছে বা খাবারের মান খারাপ?',
      ta: 'விற்பனையாளர் அதிக கட்டணம் வசூலிக்கிறாரா அல்லது உணவுத் தரம் சரியில்லையா?',
      te: 'వెండర్ ఎక్కువ డబ్బు వసూలు చేస్తున్నారా లేదా ఆహార నాణ్యత బాగోలేదా?',
      mr: 'विक्रेता जादा पैसे आकारत आहे किंवा जेवणाचा दर्जा खराब आहे का?',
      gu: 'વેન્ડર વધુ પૈસા લઈ રહ્યો છે કે ખોરાકની ગુણવત્તા ખરાબ છે?',
      kn: 'ಮಾರಾಟಗಾರರು ಹೆಚ್ಚಿನ ಬೆಲೆ ಕೇಳುತ್ತಿದ್ದಾರೆಯೇ ಅಥವಾ ಆಹಾರದ ಗುಣಮಟ್ಟ ಕಳಪೆಯಾಗಿದೆಯೇ?',
      ml: 'വിൽപ്പനക്കാരൻ അമിത വില ഈടാക്കുന്നുണ്ടോ അതോ ഭക്ഷണത്തിന്റെ ഗുണനിലവാരം മോശമാണോ?',
      pa: 'ਵੈਂਡਰ ਵੱਧ ਪੈਸੇ ਲੈ ਰਿਹਾ ਹੈ ਜਾਂ ਖਾਣੇ ਦੀ ਗੁਣਵੱਤਾ ਖਰਾਬ ਹੈ?',
      od: 'ବିକ୍ରେତା ଅଧିକ ଦାମ ନେଉଛନ୍ତି କିମ୍ବା ଖାଦ୍ୟର ମାନ ଖରାପ ଅଛି କି?',
    },
    answer: {
      en: 'Always ask for a printed bill. Report overcharging or stale food to @IRCTCofficial and RailMadad (139), or order verified fixed-price meals ahead of your next station.',
      hi: 'हमेशा प्रिंटेड बिल मांगें। ओवरचार्जिंग या खराब खाने की शिकायत @IRCTCofficial और 139 पर करें, या अगले स्टेशन के लिए फिक्स्ड-प्राइस खाना ऑर्डर करें।',
      hinglish: 'Hamesha printed bill mangein. Overcharging ya kharab food ki complaint @IRCTCofficial aur 139 par karein, ya verified fixed-price meal order karein.',
      bn: 'সর্বদা প্রিন্টেড বিল চান। বেশি দাম বা খারাপ খাবারের অভিযোগ @IRCTCofficial ও ১৩৯-এ জানান, অথবা ভেরিফায়েড ফিক্সড-প্রাইস খাবার অর্ডার করুন।',
      ta: 'எப்போதும் அச்சிடப்பட்ட ரசீது கேளுங்கள். அதிக கட்டணம் அல்லது கெட்ட உணவை @IRCTCofficial மற்றும் 139-இல் புகார் செய்யுங்கள்.',
      te: 'ఎల్లప్పుడూ ప్రింటెడ్ బిల్లు అడగండి. ఎక్కువ ఛార్జీ లేదా చెడిపోయిన ఆహారంపై @IRCTCofficial మరియు 139లో ఫిర్యాదు చేయండి.',
      mr: 'नेहमी प्रिंटेड बिल मागा. जादा दर किंवा खराब जेवणाची तक्रार @IRCTCofficial आणि १३९ वर करा, किंवा फिक्स्ड-प्राईस जेवण ऑर्डर करा.',
      gu: 'હંમેશા પ્રિન્ટેડ બિલ માંગો. વધુ ભાવ કે ખરાબ ખોરાકની ફરિયાદ @IRCTCofficial અને 139 પર કરો, અથવા ફિક્સ-પ્રાઈસ ભોજન ઓર્ડર કરો.',
      kn: 'ಯಾವಾಗಲೂ ಮುದ್ರಿತ ಬಿಲ್ ಕೇಳಿ. ಹೆಚ್ಚುವರಿ ಶುಲ್ಕ ಅಥವಾ ಕಳಪೆ ಆಹಾರದ ಬಗ್ಗೆ @IRCTCofficial ಮತ್ತು 139 ಗೆ ದೂರು ನೀಡಿ.',
      ml: 'എപ്പോഴും പ്രിന്റ് ചെയ്ത ബിൽ ചോദിക്കുക. അമിത വിലയെയോ മോശം ഭക്ഷണത്തെയോ കുറിച്ച് @IRCTCofficial, 139 എന്നിവയിൽ പരാതിപ്പെടുക.',
      pa: 'ਹਮੇਸ਼ਾ ਪ੍ਰਿੰਟਿਡ ਬਿੱਲ ਮੰਗੋ। ਵੱਧ ਪੈਸੇ ਜਾਂ ਖਰਾਬ ਖਾਣੇ ਦੀ ਸ਼ਿਕਾਇਤ @IRCTCofficial ਅਤੇ 139 \'ਤੇ ਕਰੋ।',
      od: 'ସର୍ବଦା ପ୍ରିଣ୍ଟେଡ୍ ବିଲ୍ ମାଗନ୍ତୁ। ଅଧିକ ଦର କିମ୍ବା ଖରାପ ଖାଦ୍ୟ ବିଷୟରେ @IRCTCofficial ଏବଂ ୧୩୯ ରେ ଅଭିଯୋଗ କରନ୍ତୁ।',
    },
    actions: [
      { label: 'Report Catering Issue', fn: "openShareComplaintModal('catering')" },
      { label: 'Order Verified Food', fn: "openUtilityModal('food')" },
    ],
  },
  {
    id: 'missed_train',
    category: {
      en: 'Boarding / Missed', hi: 'बोर्डिंग / ट्रेन छूटना', hinglish: 'Boarding / Missed',
      bn: 'বোর্ডিং / ট্রেন মিস', ta: 'ஏறும் இடம் / ரயில் தவறுதல்', te: 'బోర్డింగ్ / రైలు మిస్',
      mr: 'बोर्डिंग / ट्रेन चुकणे', gu: 'બોર્ડિંગ / ટ્રેન ચૂકી જવી', kn: 'ಬೋರ್ಡಿಂಗ್ / ರೈಲು ತಪ್ಪಿದಾಗ',
      ml: 'ബോർഡിംഗ് / ട്രെയിൻ നഷ്ടമായാൽ', pa: 'ਬੋਰਡਿੰਗ / ਟ੍ਰੇਨ ਛੁੱਟਣਾ', od: 'ବୋର୍ଡିଂ / ଟ୍ରେନ୍ ଛାଡ଼ିଯିବା',
    },
    question: {
      en: 'I missed my train or need to change my boarding station?',
      hi: 'मेरी ट्रेन छूट गई है या मुझे बोर्डिंग स्टेशन बदलना है?',
      hinglish: 'Meri train chhoot gayi ya boarding station change karna hai?',
      bn: 'আমার ট্রেন মিস হয়েছে বা বোর্ডিং স্টেশন বদলাতে হবে?',
      ta: 'என் ரயிலைத் தவறவிட்டேன் அல்லது ஏறும் நிலையத்தை மாற்ற வேண்டுமா?',
      te: 'నా రైలు మిస్ అయింది లేదా బోర్డింగ్ స్టేషన్ మార్చుకోవాలా?',
      mr: 'माझी ट्रेन चुकली आहे किंवा मला बोर्डिंग स्टेशन बदलायचे आहे का?',
      gu: 'મારી ટ્રેન ચૂકી ગઈ છે કે મારે બોર્ડિંગ સ્ટેશન બદલવું છે?',
      kn: 'ನನ್ನ ರೈಲು ತಪ್ಪಿಹೋಗಿದೆ ಅಥವಾ ಬೋರ್ಡಿಂಗ್ ನಿಲ್ದಾಣವನ್ನು ಬದಲಾಯಿಸಬೇಕೇ?',
      ml: 'എനിക്ക് ട്രെയിൻ നഷ്ടമായി അല്ലെങ്കിൽ ബോർഡിംഗ് സ്റ്റേഷൻ മാറ്റണമോ?',
      pa: 'ਮੇਰੀ ਟ੍ਰੇਨ ਛੁੱਟ ਗਈ ਹੈ ਜਾਂ ਬੋਰਡਿੰਗ ਸਟੇਸ਼ਨ ਬਦਲਣਾ ਹੈ?',
      od: 'ମୋ ଟ୍ରେନ୍ ଛାଡ଼ିଯାଇଛି କିମ୍ବା ବୋର୍ଡିଂ ଷ୍ଟେସନ୍ ବଦଳାଇବାକୁ ପଡ଼ିବ କି?',
    },
    answer: {
      en: 'Boarding station can be changed online on IRCTC up to 24 hours before departure (once only). After missing a train, TTE holds your berth for up to 2 stops or 1 hour before reassigning.',
      hi: 'प्रस्थान से 24 घंटे पहले तक IRCTC पर बोर्डिंग स्टेशन बदला जा सकता है। ट्रेन छूटने पर TTE 2 स्टॉप या 1 घंटे तक सीट होल्ड रखते हैं।',
      hinglish: 'Departure se 24 hrs pehle tak IRCTC par boarding station change ho sakta hai. Train miss hone par TTE 2 stops ya 1 hour tak seat hold rakhte hain.',
      bn: 'যাত্রা শুরুর ২৪ ঘণ্টা আগে পর্যন্ত IRCTC-তে বোর্ডিং স্টেশন পরিবর্তন করা যায়। ট্রেন মিস হলে TTE ২টি স্টপেজ বা ১ ঘণ্টা পর্যন্ত সিট ধরে রাখেন।',
      ta: 'புறப்படுவதற்கு 24 மணி நேரத்திற்கு முன் IRCTC-இல் ஏறும் நிலையத்தை மாற்றலாம். ரயில் தவறினால் TTE 2 நிறுத்தங்கள் அல்லது 1 மணி நேரம் வரை இருக்கையை வைத்திருப்பார்.',
      te: 'రైలు బయలుదేరడానికి 24 గంటల ముందు వరకు IRCTC లో బోర్డింగ్ స్టేషన్ మార్చుకోవచ్చు. రైలు మిస్ అయితే TTE 2 స్టాపులు లేదా 1 గంట వరకు సీటును ఉంచుతారు.',
      mr: 'प्रवासापूर्वी २४ तास आधीपर्यंत IRCTC वर बोर्डिंग स्टेशन बदलता येते. ट्रेन चुकल्यास TTE २ थांबे किंवा १ तास बर्थ राखून ठेवतात.',
      gu: 'ટ્રેન ઉપડવાના 24 કલાક પહેલા સુધી IRCTC પર બોર્ડિંગ સ્ટેશન બદલી શકાય છે. ટ્રેન ચૂકી જવા પર TTE 2 સ્ટોપ કે 1 કલાક સુધી સીટ હોલ્ડ રાખે છે.',
      kn: 'ಪ್ರಯಾಣದ 24 ಗಂಟೆಗಳ ಮೊದಲು IRCTC ಯಲ್ಲಿ ಬೋರ್ಡಿಂಗ್ ನಿಲ್ದಾಣ ಬದಲಾಯಿಸಬಹುದು. ರೈಲು ತಪ್ಪಿದರೆ TTE 2 ನಿಲ್ದಾಣ ಅಥವಾ 1 ಗಂಟೆಯವರೆಗೆ ಸೀಟ್ ಕಾಯ್ದಿರಿಸುತ್ತಾರೆ.',
      ml: 'യാത്രയ്ക്ക് 24 മണിക്കൂർ മുമ്പ് വരെ IRCTC-യിൽ ബോർഡിംഗ് സ്റ്റേഷൻ മാറ്റാം. ട്രെയിൻ നഷ്ടമായാൽ TTE 2 സ്റ്റോപ്പുകൾ അല്ലെങ്കിൽ 1 മണിക്കൂർ വരെ സീറ്റ് സൂക്ഷിക്കും.',
      pa: 'ਰਵਾਨਗੀ ਤੋਂ 24 ਘੰਟੇ ਪਹਿਲਾਂ ਤੱਕ IRCTC \'ਤੇ ਬੋਰਡਿੰਗ ਸਟੇਸ਼ਨ ਬਦਲਿਆ ਜਾ ਸਕਦਾ ਹੈ। ਟ੍ਰੇਨ ਛੁੱਟਣ \'ਤੇ TTE 2 ਸਟਾਪ ਜਾਂ 1 ਘੰਟੇ ਤੱਕ ਸੀਟ ਰੱਖਦੇ ਹਨ।',
      od: 'ଯାତ୍ରା ପୂର୍ବରୁ ୨୪ ଘଣ୍ଟା ପର୍ଯ୍ୟନ୍ତ IRCTC ରେ ବୋର୍ଡିଂ ଷ୍ଟେସନ୍ ବଦଳାଯାଇପାରିବ। ଟ୍ରେନ୍ ଛାଡ଼ିଗଲେ TTE ୨ଟି ଷ୍ଟପ୍ କିମ୍ବା ୧ ଘଣ୍ଟା ପର୍ଯ୍ୟନ୍ତ ସିଟ୍ ରଖନ୍ତି।',
    },
    actions: [
      { label: 'Book Another Ticket', fn: "closeSupportBotModal(); openTicketBookingModal();" },
    ],
  },
  {
    id: 'security',
    category: {
      en: 'Security / Theft', hi: 'सुरक्षा / चोरी', hinglish: 'Security / Chori',
      bn: 'নিরাপত্তা / চুরি', ta: 'பாதுகாப்பு / திருட்டு', te: 'భద్రత / దొంగతనం',
      mr: 'सुरक्षा / चोरी', gu: 'સુરક્ષા / ચોરી', kn: 'ಭದ್ರತೆ / ಕಳ್ಳತನ',
      ml: 'സുരക്ഷ / മോഷണം', pa: 'ਸੁਰੱਖਿਆ / ਚੋਰੀ', od: 'ସୁରକ୍ଷା / ଚୋରି',
    },
    question: {
      en: 'Lost luggage, theft, or harassment onboard?',
      hi: 'सामान खो गया, चोरी हुई, या ट्रेन में कोई समस्या है?',
      hinglish: 'Saman kho gaya, chori hui, ya train mein safety issue hai?',
      bn: 'জিনিসপত্র হারিয়েছে, চুরি হয়েছে বা নিরাপত্তা সংক্রান্ত সমস্যা?',
      ta: 'உடைமைகள் தொலைந்துவிட்டதா, திருட்டா அல்லது பாதுகாப்புப் பிரச்சினையா?',
      te: 'లగేజీ పోయిందా, దొంగతనం జరిగిందా లేదా భద్రతా సమస్య ఉందా?',
      mr: 'सामान हरवले, चोरी झाली किंवा ट्रेनमध्ये सुरक्षेचा प्रश्न आहे का?',
      gu: 'સામાન ખોવાઈ ગયો, ચોરી થઈ કે ટ્રેનમાં સુરક્ષાની સમસ્યા છે?',
      kn: 'ಲಗೇಜ್ ಕಳೆದುಹೋಗಿದೆಯೇ, ಕಳ್ಳತನವಾಗಿದೆಯೇ ಅಥವಾ ಸುರಕ್ಷತಾ ಸಮಸ್ಯೆ ಇದೆಯೇ?',
      ml: 'ബാഗ് നഷ്ടപ്പെട്ടോ, മോഷണം നടന്നോ അതോ യാത്രയിൽ സുരക്ഷാ പ്രശ്നമുണ്ടോ?',
      pa: 'ਸਾਮਾਨ ਗੁਆਚ ਗਿਆ, ਚੋਰੀ ਹੋਈ ਜਾਂ ਟ੍ਰੇਨ ਵਿੱਚ ਸੁਰੱਖਿਆ ਦੀ ਸਮੱਸਿਆ ਹੈ?',
      od: 'ଜିନିଷ ହଜିଯାଇଛି, ଚୋରି ହୋଇଛି କିମ୍ବା ଟ୍ରେନରେ ସୁରକ୍ଷା ସମସ્યા ଅଛି କି?',
    },
    answer: {
      en: 'Dial 139 or RPF Helpline 182 immediately so Railway Protection Force personnel meet you onboard or at the next station. Share your Train #, Coach, and Seat for rapid escalation.',
      hi: 'तुरंत 139 या RPF हेल्पलाइन 182 पर कॉल करें ताकि RPF स्टाफ ट्रेन में या अगले स्टेशन पर आपकी मदद कर सके।',
      hinglish: 'Turant 139 ya RPF Helpline 182 dial karein taaki RPF staff train mein ya agle station par aapki madad kar sake.',
      bn: 'অবিলম্বে ১৩৯ বা RPF হেল্পলাইন ১৮২-এ কল করুন যাতে RPF কর্মীরা ট্রেনে বা পরবর্তী স্টেশনে সাহায্য করতে পারেন।',
      ta: 'உடனடியாக 139 அல்லது RPF உதவி எண் 182-க்கு அழைக்கவும். ரயில்வே பாதுகாப்புப் படை அடுத்த நிலையத்தில் உதவும்.',
      te: 'వెంటనే 139 లేదా RPF హెల్ప్‌లైన్ 182 కు కాల్ చేయండి. తదుపరి స్టేషన్‌లో RPF సిబ్బంది మీకు సహాయం చేస్తారు.',
      mr: 'त्वरित १३९ किंवा RPF हेल्पलाइन १८२ वर कॉल करा जेणेकरून RPF कर्मचारी पुढील स्थानकावर तुम्हाला मदत करतील.',
      gu: 'તાત્કાલિક 139 અથવા RPF હેલ્પલાઇન 182 પર કોલ કરો જેથી RPF સ્ટાફ આગામી સ્ટેશન પર તમારી મદદ કરી શકે.',
      kn: 'ತಕ್ಷಣ 139 ಅಥವಾ RPF ಸಹಾಯವಾಣಿ 182 ಗೆ ಕರೆ ಮಾಡಿ, RPF ಸಿಬ್ಬಂದಿ ಮುಂದಿನ ನಿಲ್ದಾಣದಲ್ಲಿ ನಿಮಗೆ ಸಹಾಯ ಮಾಡುತ್ತಾರೆ.',
      ml: 'ഉടൻ 139 അല്ലെങ്കിൽ RPF ഹെൽപ്പ്‌ലൈൻ 182-ൽ വിളിക്കുക. അടുത്ത സ്റ്റേഷനിൽ RPF ഉദ്യോഗസ്ഥർ സഹായത്തിന് എത്തും.',
      pa: 'ਤੁਰੰਤ 139 ਜਾਂ RPF ਹੈਲਪਲਾਈਨ 182 \'ਤੇ ਕਾਲ ਕਰੋ ਤਾਂ ਜੋ RPF ਸਟਾਫ ਅਗਲੇ ਸਟੇਸ਼ਨ \'ਤੇ ਤੁਹਾਡੀ ਮਦਦ ਕਰ ਸਕੇ।',
      od: 'ତୁରନ୍ତ ୧୩୯ କିମ୍ବା RPF ହେଲ୍ପଲାଇନ୍ ୧୮୨ କୁ କଲ୍ କରନ୍ତୁ ଯାହାଫଳରେ RPF କର୍ମଚାରୀ ପରବର୍ତ୍ତୀ ଷ୍ଟେସନରେ ସାହାଯ୍ୟ କରିପାରିବେ।',
    },
    actions: [
      { label: 'Escalate Security Complaint', fn: "openShareComplaintModal('security')" },
    ],
  },
];

let foodCart = {}; // { itemId: qty }

// ---------------------------------------------------------------------------
// App-Wide Language Preference (Settings + Support Bot + AI Voice Sync)
// ---------------------------------------------------------------------------
function setAppLanguage(lang) {
  currentAppLang = APP_LANG_TO_BCP47[lang] ? lang : 'en';
  try {
    localStorage.setItem(APP_LANG_KEY, currentAppLang);
  } catch (e) {}

  ['settings-language', 'support-bot-lang'].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.value = currentAppLang;
  });

  const sarvamLang = document.getElementById('sarvam-lang');
  if (sarvamLang) {
    sarvamLang.value = APP_LANG_TO_BCP47[currentAppLang] || 'en-IN';
  }

  if (currentPage === 'support-bot') {
    renderSupportCategories();
    renderSupportQuestions();
    const thread = document.getElementById('support-bot-thread');
    if (thread && thread.dataset.empty !== 'false') {
      ensureSupportWelcome();
    }
  }
}

function getActiveStationContext() {
  const td = currentTrainPageData || currentVoiceTrainData;
  if (td) {
    const st = td.target_station || td.next_station || td.last_reported_station;
    if (st) {
      return {
        code: st.station_code || '',
        name: st.station_name || st.station_code || 'Current Station',
        trainNumber: td.train_number || '',
        trainName: td.train_name || '',
      };
    }
  }
  const dashTarget = acControllers?.targetStation?.selectedItem;
  if (dashTarget) {
    return { code: dashTarget.station_code, name: dashTarget.station_name, trainNumber: '', trainName: '' };
  }
  const dashTo = acControllers?.to?.selectedItem;
  if (dashTo) {
    return { code: dashTo.station_code, name: dashTo.station_name, trainNumber: '', trainName: '' };
  }
  return { code: 'NDLS', name: 'New Delhi', trainNumber: '', trainName: '' };
}

// ---------------------------------------------------------------------------
// Utility Normal View (Hotels, Hospitals, Food Order, Settings)
// ---------------------------------------------------------------------------
function openUtilityModal(tab) {
  const tabs = ['hotel', 'hospital', 'food', 'settings'];
  currentUtilityTab = tabs.includes(tab) ? tab : 'hotel';
  showPage('utility', { pushHash: false });

  tabs.forEach((t) => {
    const btn = document.getElementById(`util-tab-${t}`);
    const panel = document.getElementById(`util-panel-${t}`);
    const active = t === currentUtilityTab;
    if (btn) {
      btn.className = active
        ? 'py-2 px-2 rounded-xl font-bold bg-sky-600 text-white shadow text-xs transition'
        : 'py-2 px-2 rounded-xl font-semibold text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs transition';
    }
    if (panel) panel.classList.toggle('hidden', !active);
  });

  const ctx = getActiveStationContext();
  if (currentUtilityTab === 'hotel') renderHotelUtility(ctx);
  if (currentUtilityTab === 'hospital') renderHospitalUtility(ctx);
  if (currentUtilityTab === 'food') renderFoodUtility(ctx);
  if (currentUtilityTab === 'settings') renderSettingsUtility();
}

function closeUtilityModal() {
  if (typeof returnFromPanelPage === 'function') {
    returnFromPanelPage();
  } else {
    document.getElementById('utility-modal')?.classList.add('hidden');
  }
}

function renderHotelUtility(ctx) {
  const stInput = document.getElementById('hotel-station-input');
  if (stInput && !stInput.value.trim()) stInput.value = `${ctx.name} (${ctx.code})`;
  refreshHotelLinks();
}

function refreshHotelLinks() {
  const stationQuery = (document.getElementById('hotel-station-input')?.value || 'New Delhi Railway Station').trim();
  const list = document.getElementById('hotel-results-list');
  const qMaps = encodeURIComponent(`hotels near ${stationQuery} railway station India`);

  const suggestions = [
    { name: `IRCTC Retiring Rooms & Dormitory — ${stationQuery}`, tag: 'Inside Station', price: '₹400 – ₹1,800', url: 'https://www.rr.irctctourism.com/' },
    { name: `Budget Transit Stays near ${stationQuery}`, tag: '0.2 – 0.8 km', price: '₹800 – ₹2,000', url: `https://www.google.com/maps/search/?api=1&query=${qMaps}` },
    { name: `Verified Business Hotels near ${stationQuery}`, tag: '1 – 2 km', price: '₹2,200 – ₹4,500', url: `https://www.google.com/maps/search/?api=1&query=${qMaps}` },
  ];

  list.innerHTML = suggestions.map((s) => `
    <div class="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3">
      <div class="min-w-0">
        <div class="font-bold text-xs sm:text-sm text-slate-900 dark:text-white truncate">${escapeHtml(s.name)}</div>
        <div class="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">${escapeHtml(s.tag)} • ${escapeHtml(s.price)}</div>
      </div>
      <a href="${s.url}" target="_blank" rel="noopener noreferrer"
        class="shrink-0 px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold transition">
        Explore →
      </a>
    </div>
  `).join('');
}

function renderHospitalUtility(ctx) {
  const stInput = document.getElementById('hospital-station-input');
  if (stInput && !stInput.value.trim()) stInput.value = `${ctx.name} (${ctx.code})`;
  refreshHospitalLinks();
}

function refreshHospitalLinks() {
  const stationQuery = (document.getElementById('hospital-station-input')?.value || 'New Delhi Railway Station').trim();
  const list = document.getElementById('hospital-results-list');
  const qMaps = encodeURIComponent(`hospital emergency near ${stationQuery} railway station India`);

  list.innerHTML = `
    <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
      <a href="tel:139" class="p-3 rounded-xl bg-rose-500/15 border border-rose-500/40 text-rose-700 dark:text-rose-200 font-bold text-center hover:bg-rose-500/25 transition">📞 Railway Medical 139</a>
      <a href="tel:108" class="p-3 rounded-xl bg-amber-500/15 border border-amber-500/40 text-amber-800 dark:text-amber-200 font-bold text-center hover:bg-amber-500/25 transition">🚑 Ambulance 108</a>
      <a href="https://www.google.com/maps/search/?api=1&query=${qMaps}" target="_blank" rel="noopener noreferrer"
        class="p-3 rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-bold text-center transition">🗺️ Nearest Hospitals</a>
    </div>
    <div class="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-1 text-xs">
      <div class="font-bold text-slate-900 dark:text-white">Station Medical Room &amp; Divisional Railway Hospital (${escapeHtml(stationQuery)})</div>
      <p class="text-slate-600 dark:text-slate-400">Most major junctions provide a First-Aid Post at Station Master's office and rapid ambulance tie-ups. Use the map link above to locate 24×7 trauma &amp; emergency hospitals around ${escapeHtml(stationQuery)}.</p>
    </div>
  `;
}

// ---------------------------------------------------------------------------
// Food Order with Booked Ticket Auto-Fill & Pre-Confirmation Step
// ---------------------------------------------------------------------------
function renderFoodUtility(ctx) {
  document.getElementById('food-select-step').classList.remove('hidden');
  document.getElementById('food-confirm-step').classList.add('hidden');
  document.getElementById('food-order-status').classList.add('hidden');

  const tickets = getBookedTickets();
  const ticketBanner = document.getElementById('food-ticket-banner');
  const ticketSelectWrap = document.getElementById('food-ticket-select-wrap');
  const ticketSelect = document.getElementById('food-ticket-select');

  if (tickets.length > 0) {
    ticketBanner.className = 'p-3 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-xs flex flex-wrap items-center justify-between gap-2';
    ticketBanner.innerHTML = `<span class="text-emerald-800 dark:text-emerald-200">🎫 <strong>Booked Ticket Found:</strong> Auto-filled passenger &amp; seat details from PNR <code>${escapeHtml(tickets[0].pnr)}</code>.</span>`;

    ticketSelectWrap.classList.remove('hidden');
    ticketSelect.innerHTML = tickets.map((t, idx) =>
      `<option value="${idx}">PNR ${escapeHtml(t.pnr)} • ${escapeHtml(t.trainNumber)} (${escapeHtml(t.coachSeat)})</option>`
    ).join('');
    applyBookedTicketToFoodForm(0);
  } else {
    ticketBanner.className = 'p-3 rounded-xl bg-amber-500/15 border border-amber-500/30 text-xs flex flex-wrap items-center justify-between gap-2';
    ticketBanner.innerHTML = `
      <span class="text-amber-800 dark:text-amber-200">ℹ️ No booked ticket found — please enter your Delivery Station, Train #, and Coach/Seat below (or book a ticket first).</span>
      <button type="button" onclick="closeUtilityModal(); openTicketBookingModal();" class="px-2.5 py-1 rounded-lg bg-amber-500 text-slate-950 font-bold text-[11px]">🎫 Book Ticket</button>
    `;
    ticketSelectWrap.classList.add('hidden');

    const stEl = document.getElementById('food-station-input');
    const trEl = document.getElementById('food-train-input');
    if (stEl && !stEl.value.trim()) stEl.value = `${ctx.name} (${ctx.code})`;
    if (trEl && !trEl.value.trim() && ctx.trainNumber) trEl.value = ctx.trainNumber;
  }

  renderFoodMenu();
}

function applyBookedTicketToFoodForm(index) {
  const tickets = getBookedTickets();
  const t = tickets[Number(index) || 0];
  if (!t) return;
  const stEl = document.getElementById('food-station-input');
  const trEl = document.getElementById('food-train-input');
  const coachEl = document.getElementById('food-coach-input');
  const paxEl = document.getElementById('food-pax-input');

  if (stEl) stEl.value = t.toStation || t.fromStation || '';
  if (trEl) trEl.value = t.trainNumber || '';
  if (coachEl) coachEl.value = t.coachSeat || '';
  if (paxEl) paxEl.value = t.passengerName || '';
}

function updateFoodCart(itemId, delta) {
  const next = (foodCart[itemId] || 0) + delta;
  if (next <= 0) delete foodCart[itemId];
  else foodCart[itemId] = next;
  renderFoodMenu();
}

function renderFoodMenu() {
  const container = document.getElementById('food-menu-list');
  const totalEl = document.getElementById('food-cart-total');
  const orderBtn = document.getElementById('food-place-order-btn');

  let total = 0;
  let itemCount = 0;

  container.innerHTML = FOOD_MENU_ITEMS.map((item) => {
    const qty = foodCart[item.id] || 0;
    total += qty * item.price;
    itemCount += qty;
    return `
      <div class="p-3 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3 text-xs">
        <div class="min-w-0">
          <div class="flex items-center gap-1.5">
            <span class="w-2.5 h-2.5 rounded-sm border border-emerald-600 flex items-center justify-center"><span class="w-1.5 h-1.5 rounded-full bg-emerald-600"></span></span>
            <span class="font-bold text-slate-900 dark:text-white truncate">${escapeHtml(item.name)}</span>
          </div>
          <div class="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">${escapeHtml(item.stall)} • ${escapeHtml(item.prep)} • <strong class="text-emerald-600 dark:text-emerald-400">₹${item.price}</strong></div>
        </div>
        <div class="shrink-0 flex items-center gap-1.5">
          ${qty > 0 ? `
            <button type="button" onclick="updateFoodCart('${item.id}', -1)" class="w-6 h-6 rounded-lg bg-slate-200 dark:bg-slate-800 font-bold text-slate-800 dark:text-white">-</button>
            <span class="w-5 text-center font-mono font-bold text-slate-900 dark:text-white">${qty}</span>
            <button type="button" onclick="updateFoodCart('${item.id}', 1)" class="w-6 h-6 rounded-lg bg-sky-600 text-white font-bold">+</button>
          ` : `
            <button type="button" onclick="updateFoodCart('${item.id}', 1)" class="px-3 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-semibold">+ Add</button>
          `}
        </div>
      </div>
    `;
  }).join('');

  if (totalEl) totalEl.textContent = `${itemCount} item${itemCount === 1 ? '' : 's'} • ₹${total}`;
  if (orderBtn) orderBtn.disabled = itemCount === 0;
}

function reviewFoodOrderBeforeConfirm() {
  const station = (document.getElementById('food-station-input')?.value || '').trim();
  const trainNo = (document.getElementById('food-train-input')?.value || '').trim();
  const coachSeat = (document.getElementById('food-coach-input')?.value || '').trim();
  const paxName = (document.getElementById('food-pax-input')?.value || '').trim();

  const items = FOOD_MENU_ITEMS.filter((i) => foodCart[i.id] > 0);
  if (!items.length) return;
  if (!station || !trainNo || !coachSeat) {
    alert('Please fill Delivery Station, Train #, and Coach/Seat before confirming your order.');
    return;
  }

  const total = items.reduce((acc, i) => acc + foodCart[i.id] * i.price, 0);
  const itemsHtml = items.map((i) => `<li>${foodCart[i.id]}× ${escapeHtml(i.name)} — ₹${foodCart[i.id] * i.price}</li>`).join('');

  document.getElementById('food-confirm-summary').innerHTML = `
    <div class="space-y-2 text-xs">
      <div class="grid grid-cols-2 gap-2">
        <div><span class="text-slate-500 block">Delivery Station</span><strong class="text-slate-900 dark:text-white">${escapeHtml(station)}</strong></div>
        <div><span class="text-slate-500 block">Train &amp; Seat</span><strong class="text-slate-900 dark:text-white">${escapeHtml(trainNo)} • ${escapeHtml(coachSeat)}</strong></div>
        ${paxName ? `<div><span class="text-slate-500 block">Passenger</span><strong class="text-slate-900 dark:text-white">${escapeHtml(paxName)}</strong></div>` : ''}
        <div><span class="text-slate-500 block">Total Payable</span><strong class="text-emerald-600 dark:text-emerald-400 text-sm">₹${total}</strong></div>
      </div>
      <ul class="list-disc pl-5 text-slate-700 dark:text-slate-300 pt-1">${itemsHtml}</ul>
    </div>
  `;

  document.getElementById('food-select-step').classList.add('hidden');
  document.getElementById('food-confirm-step').classList.remove('hidden');
}

function backToEditFoodOrder() {
  document.getElementById('food-confirm-step').classList.add('hidden');
  document.getElementById('food-select-step').classList.remove('hidden');
}

function confirmPlaceFoodOrder() {
  const station = (document.getElementById('food-station-input')?.value || '').trim();
  const trainNo = (document.getElementById('food-train-input')?.value || '').trim();
  const coachSeat = (document.getElementById('food-coach-input')?.value || '').trim();
  const paxName = (document.getElementById('food-pax-input')?.value || '').trim();
  const statusEl = document.getElementById('food-order-status');

  const items = FOOD_MENU_ITEMS.filter((i) => foodCart[i.id] > 0).map((i) => `${foodCart[i.id]}x ${i.name}`);
  if (!items.length) return;

  const total = FOOD_MENU_ITEMS.reduce((acc, i) => acc + (foodCart[i.id] || 0) * i.price, 0);
  const orderId = 'RSF-' + Math.floor(100000 + Math.random() * 900000);
  try {
    const existing = JSON.parse(localStorage.getItem(FOOD_ORDERS_KEY) || '[]');
    existing.unshift({ orderId, station, trainNo, coachSeat, paxName, items, total, createdAt: new Date().toISOString() });
    localStorage.setItem(FOOD_ORDERS_KEY, JSON.stringify(existing.slice(0, 10)));
  } catch (e) {}

  foodCart = {};
  document.getElementById('food-confirm-step').classList.add('hidden');
  document.getElementById('food-select-step').classList.remove('hidden');
  renderFoodMenu();
  statusEl.classList.remove('hidden');
  statusEl.innerHTML = `✅ Order <strong>${escapeHtml(orderId)}</strong> confirmed for <strong>${escapeHtml(station)}</strong> (Train ${escapeHtml(trainNo)}, ${escapeHtml(coachSeat)}) • Total ₹${total}.`;
}

// ---------------------------------------------------------------------------
// Settings Panel
// ---------------------------------------------------------------------------
function renderSettingsUtility() {
  const langSel = document.getElementById('settings-language');
  if (langSel) langSel.value = currentAppLang;

  const paceSlider = document.getElementById('settings-pace-slider');
  const mainPace = document.getElementById('pace-slider');
  if (paceSlider && mainPace) {
    paceSlider.value = mainPace.value;
    document.getElementById('settings-pace-val').textContent = `${mainPace.value}x`;
  }
  const speakerSel = document.getElementById('settings-speaker');
  const mainSpeaker = document.getElementById('sarvam-speaker');
  if (speakerSel && mainSpeaker) speakerSel.value = mainSpeaker.value;
}

function syncSettingsControls() {
  const sPace = document.getElementById('settings-pace-slider');
  const mPace = document.getElementById('pace-slider');
  if (sPace && mPace) {
    mPace.value = sPace.value;
    document.getElementById('settings-pace-val').textContent = `${sPace.value}x`;
    const pv = document.getElementById('pace-val');
    if (pv) pv.textContent = `${sPace.value}x`;
  }
  const sSpk = document.getElementById('settings-speaker');
  const mSpk = document.getElementById('sarvam-speaker');
  if (sSpk && mSpk) mSpk.value = sSpk.value;
}

// ---------------------------------------------------------------------------
// Compatible Journey Share & Official Railway Complaint
// ---------------------------------------------------------------------------
function showShareToast(msg) {
  const toast = document.getElementById('sc-toast');
  if (!toast) return;
  toast.textContent = msg;
  toast.classList.remove('hidden');
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => toast.classList.add('hidden'), 3200);
}

function syncShareModeButtons(category) {
  const isShare = category === 'journey_share';
  const shareBtn = document.getElementById('sc-mode-share');
  const compBtn = document.getElementById('sc-mode-complaint');
  if (shareBtn && compBtn) {
    shareBtn.className = isShare
      ? 'py-2 px-3 rounded-lg font-bold bg-emerald-600 text-white transition'
      : 'py-2 px-3 rounded-lg font-semibold text-slate-600 dark:text-slate-300 transition';
    compBtn.className = !isShare
      ? 'py-2 px-3 rounded-lg font-bold bg-rose-600 text-white transition'
      : 'py-2 px-3 rounded-lg font-semibold text-slate-600 dark:text-slate-300 transition';
  }
}

function setShareComplaintMode(mode) {
  const catSelect = document.getElementById('sc-category');
  if (catSelect) catSelect.value = mode;
  buildShareAndComplaintText();
}

function openShareComplaintModal(presetCategory = 'delay') {
  showPage('share-complaint', { pushHash: false });

  const td = currentTrainPageData || currentVoiceTrainData;
  const trainInput = document.getElementById('sc-train-input');
  const stationInput = document.getElementById('sc-station-input');
  const pnrInput = document.getElementById('sc-pnr-input');
  const coachInput = document.getElementById('sc-coach-input');
  const catSelect = document.getElementById('sc-category');

  const tickets = getBookedTickets();
  if (tickets.length && !pnrInput.value) {
    pnrInput.value = tickets[0].pnr;
    if (!coachInput.value) coachInput.value = tickets[0].coachSeat;
    if (!trainInput.value) trainInput.value = tickets[0].trainDisplay || tickets[0].trainNumber;
  }

  if (td) {
    trainInput.value = `${td.train_number} (${td.train_name})`;
    const st = td.target_station || td.next_station || td.last_reported_station;
    if (st) stationInput.value = `${st.station_name} (${st.station_code})`;
  }
  if (catSelect && presetCategory) catSelect.value = presetCategory;
  buildShareAndComplaintText();
}

function closeShareComplaintModal() {
  if (typeof returnFromPanelPage === 'function') {
    returnFromPanelPage();
  } else {
    document.getElementById('share-complaint-modal')?.classList.add('hidden');
  }
}

function renderSharePreviewCard(category, trainVal, stationVal, coachVal, text) {
  const preview = document.getElementById('sc-preview-card');
  const countEl = document.getElementById('sc-char-count');
  if (countEl) countEl.textContent = `${(text || '').length} chars`;
  if (!preview) return;
  const isShare = category === 'journey_share';
  preview.innerHTML = `
    <div class="flex items-center justify-between gap-2">
      <span class="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${isShare ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' : 'bg-rose-500/15 text-rose-700 dark:text-rose-300'}">${isShare ? 'Live Journey Post' : 'Official Railway Grievance'}</span>
      <span class="text-[11px] font-mono text-slate-500">${escapeHtml(coachVal || 'Coach/Seat N/A')}</span>
    </div>
    <div class="font-bold text-slate-900 dark:text-white">${escapeHtml(trainVal)}${stationVal ? ` • ${escapeHtml(stationVal)}` : ''}</div>
    <p class="text-[11px] text-slate-600 dark:text-slate-300 whitespace-pre-line break-words">${escapeHtml(text)}</p>
  `;
}

function syncSharePreviewFromText() {
  const trainVal = (document.getElementById('sc-train-input')?.value || 'Indian Railways Train').trim();
  const stationVal = (document.getElementById('sc-station-input')?.value || '').trim();
  const coachVal = (document.getElementById('sc-coach-input')?.value || '').trim();
  const category = document.getElementById('sc-category')?.value || 'journey_share';
  const text = document.getElementById('sc-generated-text')?.value || '';
  syncShareModeButtons(category);
  renderSharePreviewCard(category, trainVal, stationVal, coachVal, text);
}

function buildShareAndComplaintText() {
  const trainVal = (document.getElementById('sc-train-input')?.value || 'Indian Railways Train').trim();
  const stationVal = (document.getElementById('sc-station-input')?.value || '').trim();
  const pnrVal = (document.getElementById('sc-pnr-input')?.value || '').trim();
  const coachVal = (document.getElementById('sc-coach-input')?.value || '').trim();
  const category = document.getElementById('sc-category')?.value || 'journey_share';
  const note = (document.getElementById('sc-note-input')?.value || '').trim();
  const includeLink = document.getElementById('sc-include-link')?.checked !== false;
  const td = currentTrainPageData || currentVoiceTrainData;

  syncShareModeButtons(category);

  const issueLabels = {
    journey_share: 'Live Journey Update',
    delay: 'Excessive Train Delay / No Update',
    cleanliness: 'Coach Cleanliness / Water / AC Issue',
    catering: 'Catering Overcharging / Food Hygiene Complaint',
    medical: 'Urgent Medical Assistance Needed',
    security: 'Onboard Security / RPF Assistance',
  };

  const trackUrl = `${window.location.origin}/ui`;
  let text = '';
  if (category === 'journey_share') {
    const loc = td?.current_location?.readable_location || td?.running_status || 'En route';
    const eta = td?.target_station ? `\nETA ${td.target_station.station_name}: ${td.target_station.expected_arrival || 'TBA'}` : '';
    const coachLine = coachVal ? `\nCoach/Seat: ${coachVal}` : '';
    const noteLine = note ? `\n${note}` : '';
    const linkLine = includeLink ? `\nTrack live: ${trackUrl}` : '';
    text = `🚆 Travelling on ${trainVal}${stationVal ? ` near ${stationVal}` : ''}\nStatus: ${loc}${eta}${coachLine}${noteLine}${linkLine}\n#RailSaathi #IndianRailways`;
  } else {
    text = `@RailMinIndia @RailwaySeva @IRCTCofficial\n[${issueLabels[category] || 'Passenger Grievance'}]\nTrain: ${trainVal}${stationVal ? `\nStation: ${stationVal}` : ''}${pnrVal ? `\nPNR: ${pnrVal}` : ''}${coachVal ? `\nCoach/Seat: ${coachVal}` : ''}\nIssue: ${note || 'Requesting immediate assistance from railway authorities.'}`;
  }

  const out = document.getElementById('sc-generated-text');
  if (out) out.value = text;
  renderSharePreviewCard(category, trainVal, stationVal, coachVal, text);
}

async function copyShareTextSafe(text) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch (e) {}
  const ta = document.getElementById('sc-generated-text');
  if (ta) {
    ta.select();
    try { document.execCommand('copy'); return true; } catch (e) {}
  }
  return false;
}

async function shareNativeOrCopy() {
  const text = document.getElementById('sc-generated-text')?.value || '';
  if (!text) return;
  const shareUrl = `${window.location.origin}/ui`;
  if (navigator.share) {
    try {
      await navigator.share({
        title: 'RailSaathi Live Journey Update',
        text,
        url: shareUrl,
      });
      showShareToast('✅ Shared successfully via your device share menu.');
      return;
    } catch (err) {
      if (err && err.name === 'AbortError') return;
    }
  }
  await copyShareTextSafe(text);
  showShareToast('📋 Copied post text! Paste in WhatsApp, Instagram, SMS, or any app.');
}

async function shareToSocial(platform) {
  const text = document.getElementById('sc-generated-text')?.value || '';
  if (!text) return;
  const encoded = encodeURIComponent(text);
  const shareUrl = encodeURIComponent(`${window.location.origin}/ui`);
  if (platform === 'x') {
    window.open(`https://twitter.com/intent/tweet?text=${encoded}`, '_blank', 'noopener,noreferrer');
  } else if (platform === 'whatsapp') {
    window.open(`https://wa.me/?text=${encoded}`, '_blank', 'noopener,noreferrer');
  } else if (platform === 'telegram') {
    window.open(`https://t.me/share/url?url=${shareUrl}&text=${encoded}`, '_blank', 'noopener,noreferrer');
  } else if (platform === 'sms') {
    window.location.href = `sms:?body=${encoded}`;
  } else if (platform === 'copy') {
    await copyShareTextSafe(text);
    showShareToast('✅ Post copied to clipboard — ready to paste on any app!');
  }
}

function sendRailwayComplaintEmail(provider = 'mailto') {
  const trainVal = (document.getElementById('sc-train-input')?.value || 'Train').trim();
  const category = document.getElementById('sc-category')?.value || 'delay';
  const body = document.getElementById('sc-generated-text')?.value || '';
  const to = 'railmadad@rb.railnet.gov.in,care@irctc.co.in';
  const subject = encodeURIComponent(`RailSaathi Passenger Grievance [${category.toUpperCase()}] - ${trainVal}`);
  const mailBody = encodeURIComponent(body);
  if (provider === 'gmail') {
    window.open(
      `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(to)}&su=${subject}&body=${mailBody}`,
      '_blank',
      'noopener,noreferrer'
    );
    return;
  }
  window.location.href = `mailto:${to}?subject=${subject}&body=${mailBody}`;
}

// ---------------------------------------------------------------------------
// Professional Passenger Support Chatbot (Categories + Live Search + Actions)
// ---------------------------------------------------------------------------
let currentSupportCategory = 'all';

const SUPPORT_KEYWORD_MAP = [
  { faqId: 'delay_tdr', keywords: ['delay', 'late', 'tdr', 'refund', 'cancel', 'देरी', 'लेट', 'रिफंड'] },
  { faqId: 'medical', keywords: ['medical', 'doctor', 'ambulance', 'sick', 'emergency', 'hospital', 'health', 'मेडिकल', 'डॉक्टर'] },
  { faqId: 'coach_ac', keywords: ['ac', 'cooling', 'water', 'dirty', 'toilet', 'washroom', 'clean', 'fan', 'light', 'coach', 'सफाई', 'पानी'] },
  { faqId: 'food_overcharge', keywords: ['food', 'meal', 'overcharg', 'bill', 'stale', 'pantry', 'vendor', 'thali', 'खाना', 'वेंडर'] },
  { faqId: 'missed_train', keywords: ['miss', 'missed', 'boarding', 'tte', 'berth', 'change station', 'छूट', 'बोर्डिंग'] },
  { faqId: 'security', keywords: ['theft', 'stolen', 'luggage', 'lost', 'bag', 'rpf', 'police', 'safety', 'harass', 'चोरी', 'सामान'] },
];

const SUPPORT_WELCOMES = {
  en: 'Hello! I am RailSaathi Care. Pick a category topic below or describe your railway issue (e.g. AC not working, TDR refund, lost bag) for immediate rules & helpline actions.',
  hi: 'नमस्ते! मैं RailSaathi Care हूँ। नीचे से कोई समस्या चुनें या अपनी समस्या टाइप करें (जैसे AC, रिफंड, मेडिकल या सामान खोना)।',
  hinglish: 'Namaste! Main RailSaathi Care hoon. Neeche se topic select karein ya apna problem type karein — turant railway rules aur helpline steps milenge.',
};

function openSupportBotModal() {
  showPage('support-bot', { pushHash: false });
  const sel = document.getElementById('support-bot-lang');
  if (sel) sel.value = currentAppLang;
  ensureSupportWelcome();
  renderSupportCategories();
  renderSupportQuestions();
}

function closeSupportBotModal() {
  if (typeof returnFromPanelPage === 'function') {
    returnFromPanelPage();
  } else {
    document.getElementById('support-bot-modal')?.classList.add('hidden');
  }
}

function ensureSupportWelcome() {
  const thread = document.getElementById('support-bot-thread');
  if (!thread) return;
  if (thread.dataset.empty !== 'false' || !thread.children.length) {
    thread.innerHTML = '';
    const lang = currentAppLang || 'en';
    const welcomeText = SUPPORT_WELCOMES[lang] || SUPPORT_WELCOMES.en;
    appendSupportBotReplyHtml(welcomeText, [
      { label: 'Dial RailMadad 139', href: 'tel:139' },
      { label: 'Ask AI Voice Live Status', fn: "closeSupportBotModal(); navigateTo('voice-chat');" },
    ], false);
    thread.dataset.empty = 'true';
  }
}

function clearSupportChat() {
  const thread = document.getElementById('support-bot-thread');
  if (!thread) return;
  thread.innerHTML = '';
  thread.dataset.empty = 'true';
  ensureSupportWelcome();
}

function setSupportCategoryFilter(catId) {
  currentSupportCategory = catId || 'all';
  renderSupportCategories();
  renderSupportQuestions();
}

function renderSupportCategories() {
  const bar = document.getElementById('support-bot-categories');
  if (!bar) return;
  const lang = currentAppLang || 'en';
  const cats = [{ id: 'all', label: 'All Topics' }, ...SUPPORT_FAQ_KB.map((item) => ({
    id: item.id,
    label: item.category[lang] || item.category.en,
  }))];

  bar.innerHTML = cats.map((c) => {
    const active = currentSupportCategory === c.id;
    return `
      <button type="button" onclick="setSupportCategoryFilter('${c.id}')"
        class="shrink-0 px-3 py-1 rounded-full font-semibold border transition ${
          active
            ? 'bg-sky-600 text-white border-sky-600 shadow-sm'
            : 'bg-slate-100 dark:bg-slate-950 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-800 hover:border-sky-400'
        }">
        ${escapeHtml(c.label)}
      </button>
    `;
  }).join('');
}

function renderSupportQuestions() {
  const qContainer = document.getElementById('support-bot-questions');
  if (!qContainer) return;
  const lang = currentAppLang || 'en';
  const items = currentSupportCategory === 'all'
    ? SUPPORT_FAQ_KB
    : SUPPORT_FAQ_KB.filter((x) => x.id === currentSupportCategory);

  qContainer.innerHTML = items.map((item) => `
    <button type="button" onclick="askPredefinedSupport('${item.id}')"
      class="text-left p-2.5 rounded-xl bg-slate-50 dark:bg-slate-950 hover:bg-sky-500/10 border border-slate-200 dark:border-slate-800 hover:border-sky-500/40 transition">
      <span class="text-[10px] font-bold uppercase tracking-wider text-sky-600 dark:text-sky-400 block">${escapeHtml(item.category[lang] || item.category.en)}</span>
      <span class="text-xs font-semibold text-slate-800 dark:text-slate-200">${escapeHtml(item.question[lang] || item.question.en)}</span>
    </button>
  `).join('');
}

function appendSupportUserMessage(text) {
  const thread = document.getElementById('support-bot-thread');
  if (!thread) return;
  if (thread.dataset.empty !== 'false') {
    thread.dataset.empty = 'false';
  }
  const userDiv = document.createElement('div');
  userDiv.className = 'flex justify-end';
  userDiv.innerHTML = `<div class="bg-sky-600 text-white rounded-2xl rounded-br-sm px-3.5 py-2 text-xs max-w-[85%] shadow-sm">${escapeHtml(text)}</div>`;
  thread.appendChild(userDiv);
  thread.scrollTop = thread.scrollHeight;
}

function appendSupportBotReplyHtml(answerText, actions = [], markUsed = true) {
  const thread = document.getElementById('support-bot-thread');
  if (!thread) return;
  if (markUsed) thread.dataset.empty = 'false';

  const actionsHtml = (actions || []).map((a) => {
    if (a.href) {
      return `<a href="${a.href}" class="px-2.5 py-1 rounded-lg bg-rose-600 text-white text-[11px] font-semibold inline-block">${escapeHtml(a.label)}</a>`;
    }
    return `<button type="button" onclick="${a.fn}" class="px-2.5 py-1 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-[11px] font-semibold">${escapeHtml(a.label)}</button>`;
  }).join('');

  const timeStr = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  const botDiv = document.createElement('div');
  botDiv.className = 'flex items-start gap-2 text-left';
  botDiv.innerHTML = `
    <div class="w-7 h-7 rounded-lg bg-sky-600 text-white flex items-center justify-center text-[11px] font-bold shrink-0 mt-0.5">RS</div>
    <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-2xl rounded-tl-sm p-3 text-xs text-slate-800 dark:text-slate-200 max-w-[90%] space-y-2 shadow-sm">
      <div class="flex items-center justify-between gap-2 text-[10px] text-slate-400">
        <span class="font-bold text-sky-600 dark:text-sky-400">RailSaathi Care</span>
        <span>${escapeHtml(timeStr)}</span>
      </div>
      <p class="leading-relaxed">${escapeHtml(answerText)}</p>
      ${actionsHtml ? `<div class="flex flex-wrap gap-1.5 pt-1">${actionsHtml}</div>` : ''}
    </div>
  `;
  thread.appendChild(botDiv);
  thread.scrollTop = thread.scrollHeight;
}

function askPredefinedSupport(faqId) {
  const item = SUPPORT_FAQ_KB.find((x) => x.id === faqId);
  if (!item) return;
  const lang = currentAppLang || 'en';
  const questionText = item.question[lang] || item.question.en;
  const answerText = item.answer[lang] || item.answer.en;
  appendSupportUserMessage(questionText);
  appendSupportBotReplyHtml(answerText, item.actions || []);
}

function sendSupportBotQuery() {
  const input = document.getElementById('support-bot-input');
  const query = (input?.value || '').trim();
  if (!query) return;
  input.value = '';
  appendSupportUserMessage(query);

  const lower = query.toLowerCase();
  const lang = currentAppLang || 'en';

  if (/\b(book|ticket|seat)\b/.test(lower)) {
    appendSupportBotReplyHtml(
      'You can book a confirmed ticket directly in RailSaathi (and auto-fill Food Orders with your PNR).',
      [{ label: '🎫 Open Ticket Booking', fn: 'closeSupportBotModal(); openTicketBookingModal();' }]
    );
    return;
  }

  for (const rule of SUPPORT_KEYWORD_MAP) {
    if (rule.keywords.some((kw) => lower.includes(kw))) {
      const faq = SUPPORT_FAQ_KB.find((x) => x.id === rule.faqId);
      if (faq) {
        appendSupportBotReplyHtml(faq.answer[lang] || faq.answer.en, faq.actions || []);
        return;
      }
    }
  }

  appendSupportBotReplyHtml(
    `For "${query}", you can escalate via RailMadad 139, file a formatted Railway Grievance, or ask the AI Voice Assistant for live train status & bookings.`,
    [
      { label: '🚨 File Grievance / Tag @RailwaySeva', fn: "openShareComplaintModal('delay')" },
      { label: '🎙️ Ask AI Voice Chatbot', fn: "launchVoiceWithPrompt(" + JSON.stringify(query) + ")" },
    ]
  );
}
