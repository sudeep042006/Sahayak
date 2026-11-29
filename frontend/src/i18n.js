export const LANGUAGES = [
  {code: 'en-IN', label: 'English (Auto-detect)', short: 'EN'},
  {code: 'hi-IN', label: 'हिंदी (Hindi)', short: 'HI'},
  {code: 'mr-IN', label: 'मराठी (Marathi)', short: 'MR'},
  {code: 'bn-IN', label: 'বাংলা (Bengali)', short: 'BN'},
  {code: 'ta-IN', label: 'தமிழ் (Tamil)', short: 'TA'},
  {code: 'te-IN', label: 'తెలుగు (Telugu)', short: 'TE'},
  {code: 'kn-IN', label: 'ಕನ್ನಡ (Kannada)', short: 'KN'},
  {code: 'ml-IN', label: 'മലയാളം (Malayalam)', short: 'ML'},
  {code: 'gu-IN', label: 'ગુજરાતી (Gujarati)', short: 'GU'},
  {code: 'pa-IN', label: 'ਪੰਜਾਬੀ (Punjabi)', short: 'PA'},
  {code: 'od-IN', label: 'ଓଡ଼ିଆ (Odia)', short: 'OD'},
]

const DICTIONARY = {
  'en-IN': {
    signIn: 'Sign in', getStarted: 'Get started', logout: 'Log out', language: 'Language',
    newConversation: 'New conversation', search: 'Search', close: 'Close', cancel: 'Cancel',
    confirm: 'Confirm', save: 'Save', retry: 'Try again', loading: 'Loading…',
    micDenied: 'Microphone access is blocked. Allow it in your browser, then try again.',
    listening: 'Listening', speaking: 'Sahayak is speaking', connecting: 'Connecting',
    paused: 'Paused', muted: 'Muted', endSession: 'End session', settings: 'Settings',
    today: 'Today', yesterday: 'Yesterday', previousSeven: 'Previous seven days', older: 'Older', pinned: 'Pinned',
    demoData: 'Seeded demo data',
  },
  'hi-IN': {
    signIn: 'साइन इन', getStarted: 'शुरू करें', logout: 'लॉग आउट', language: 'भाषा',
    newConversation: 'नई बातचीत', search: 'खोजें', close: 'बंद करें', cancel: 'रद्द करें',
    confirm: 'पुष्टि करें', save: 'सहेजें', retry: 'फिर से प्रयास करें', loading: 'लोड हो रहा है…',
    micDenied: 'माइक्रोफ़ोन की अनुमति ब्लॉक है। ब्राउज़र में अनुमति दें और फिर प्रयास करें।',
    listening: 'सुन रहे हैं', speaking: 'सहायक बोल रही है', connecting: 'कनेक्ट हो रहा है',
    paused: 'रुका हुआ', muted: 'म्यूट', endSession: 'सत्र समाप्त करें', settings: 'सेटिंग्स',
    today: 'आज', yesterday: 'कल', previousSeven: 'पिछले सात दिन', older: 'पहले', pinned: 'पिन किया',
    demoData: 'डेमो डेटा',
  },
  'mr-IN': {
    signIn: 'साइन इन', getStarted: 'सुरू करा', logout: 'लॉग आउट', language: 'भाषा',
    newConversation: 'नवीन संभाषण', search: 'शोधा', close: 'बंद करा', cancel: 'रद्द करा',
    confirm: 'पुष्टी करा', save: 'जतन करा', retry: 'पुन्हा प्रयत्न करा', loading: 'लोड होत आहे…',
    micDenied: 'माइक्रोफोनची परवानगी ब्लॉक आहे. ब्राउझरमध्ये परवानगी द्या.',
    listening: 'ऐकत आहे', speaking: 'सहाय्यक बोलत आहे', connecting: 'कनेक्ट होत आहे',
    paused: 'थांबवले', muted: 'म्यूट', endSession: 'सेशन संपवा', settings: 'सेटिंग्ज',
    today: 'आज', yesterday: 'काल', previousSeven: 'मागील सात दिवस', older: 'आधी', pinned: 'पिन केलेले',
    demoData: 'डेमो डेटा',
  },
}

export function t(key, language = 'en-IN') {
  return DICTIONARY[language]?.[key] || DICTIONARY['en-IN'][key] || key
}
