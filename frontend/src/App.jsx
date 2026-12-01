import { useRef, useState } from 'react';
import { AboutModal } from './components/AboutModal';
import { ChatThread } from './components/ChatThread';
import { Composer } from './components/Composer';
import { Header } from './components/Header';
import { SourcesModal } from './components/SourcesModal';
import { AudioPlaybackProvider } from './hooks/useAudio';
import { useAsk } from './hooks/useAsk';
import { useLanguage } from './hooks/useLanguage';

export default function App() {
  const {
    languages,
    activeLanguage,
    strings,
    isReady,
    selectLanguage,
  } = useLanguage();

  const {
    messages,
    pinnedEmergency,
    isLoading,
    isLongWait,
    inlineError,
    setInlineError,
    dismissEmergency,
    sendQuestion,
  } = useAsk({ activeLanguage, strings });

  const [aboutOpen, setAboutOpen] = useState(false);
  const [sourcesOpen, setSourcesOpen] = useState(false);
  const aboutButtonRef = useRef(null);

  if (!isReady) {
    return (
      <div className="min-h-screen bg-bg flex items-center justify-center p-4">
        <div
          role="status"
          aria-live="polite"
          className="rounded-[12px] bg-surface border border-border px-6 py-4 flex items-center gap-3 text-text"
        >
          <span className="w-5 h-5 rounded-full border-2 border-primary border-t-transparent animate-spin" />
          <span>{strings.loading}</span>
        </div>
      </div>
    );
  }

  return (
    <AudioPlaybackProvider activeLanguageCode={activeLanguage.code}>
      <div className="min-h-screen bg-bg text-text flex flex-col">
        <Header
          strings={strings}
          languages={languages}
          activeLanguage={activeLanguage}
          onSelectLanguage={selectLanguage}
          onOpenAbout={() => setAboutOpen(true)}
          aboutButtonRef={aboutButtonRef}
        />

        <ChatThread
          messages={messages}
          pinnedEmergency={pinnedEmergency}
          isLoading={isLoading}
          isLongWait={isLongWait}
          languages={languages}
          activeLanguage={activeLanguage}
          strings={strings}
          onSendQuestion={sendQuestion}
          onDismissEmergency={dismissEmergency}
        />

        <Composer
          strings={strings}
          topics={activeLanguage.quick_topics}
          speechLocale={activeLanguage.speech_recognition_locale}
          isLoading={isLoading}
          inlineError={inlineError}
          onClearError={() => setInlineError('')}
          onSend={sendQuestion}
        />

        <AboutModal
          isOpen={aboutOpen}
          strings={strings}
          onClose={() => setAboutOpen(false)}
          onOpenSources={() => setSourcesOpen(true)}
          returnFocusRef={aboutButtonRef}
        />

        <SourcesModal
          isOpen={sourcesOpen}
          languages={languages}
          strings={strings}
          onClose={() => setSourcesOpen(false)}
          returnFocusRef={aboutButtonRef}
        />
      </div>
    </AudioPlaybackProvider>
  );
}
