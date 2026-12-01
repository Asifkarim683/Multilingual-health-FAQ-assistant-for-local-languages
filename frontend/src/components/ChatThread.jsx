import { useEffect, useRef } from 'react';
import { BookOpen, Info } from 'lucide-react';
import { AnswerCard } from './AnswerCard';
import {
  EmergencyCard,
  ErrorCard,
  LoadingSkeleton,
  OutOfScopeCard,
  RefusalCard,
} from './SafetyAndStateCards';

export function ChatThread({
  messages,
  pinnedEmergency,
  isLoading,
  isLongWait,
  languages,
  activeLanguage,
  strings,
  onSendQuestion,
  onDismissEmergency,
}) {
  const latestCardRef = useRef(null);

  useEffect(() => {
    const el = latestCardRef.current;
    if (el && typeof el.scrollIntoView === 'function') {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [messages.length, isLoading]);

  const handleReAsk = (question, targetCode, isExample = true) => {
    onSendQuestion(question, { targetLanguage: targetCode, isExample });
  };

  return (
    <main className="flex-1 max-w-tablet lg:max-w-desktop w-full mx-auto px-4 md:px-6 pt-4 pb-44 space-y-4">
      {pinnedEmergency && (
        <EmergencyCard
          payload={pinnedEmergency}
          strings={strings}
          onDismiss={onDismissEmergency}
        />
      )}

      {messages.length === 0 ? (
        <section className="space-y-4 pt-2">
          <div className="rounded-[12px] bg-surface border border-border p-4 space-y-3">
            <div className="flex items-start gap-3">
              <span className="w-10 h-10 rounded-full bg-primary-soft border border-primary-border flex items-center justify-center shrink-0">
                <BookOpen size={20} strokeWidth={1.75} className="text-primary" />
              </span>
              <div className="space-y-1">
                <h2 className="text-[17px] leading-[26px] font-semibold text-text">
                  {strings.app_title}
                </h2>
                <p className="text-text-muted text-[15px] leading-[22px]">
                  {activeLanguage.disclaimer}
                </p>
              </div>
            </div>

            {activeLanguage.status === 'experimental' && (
              <div className="rounded-[8px] bg-warning-bg border border-warning-border px-3 py-2 flex items-start gap-2 text-[13px] leading-[20px] text-warning">
                <Info size={18} strokeWidth={1.75} className="shrink-0 mt-0.5" />
                <span>{strings.experimental_notice}</span>
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {activeLanguage.example_questions.map((question) => (
              <button
                key={question}
                type="button"
                onClick={() => onSendQuestion(question, { isExample: true })}
                className="min-h-[44px] p-4 rounded-[12px] bg-surface border border-border hover:bg-primary-soft hover:border-primary-border text-left text-text transition-colors duration-150"
              >
                {question}
              </button>
            ))}
          </div>
        </section>
      ) : (
        <div className="space-y-4" aria-live="polite">
          {messages.map((item, idx) => {
            const isLast = idx === messages.length - 1;
            const attachRef = isLast && !isLoading ? latestCardRef : null;

            if (item.role === 'user') {
              return (
                <div key={item.id} className="flex justify-end">
                  <div className="max-w-[85%] rounded-[12px] bg-primary text-white px-4 py-3 break-words">
                    {item.text}
                  </div>
                </div>
              );
            }

            if (item.role === 'error') {
              return (
                <div key={item.id} ref={attachRef}>
                  <ErrorCard
                    errorItem={item}
                    strings={strings}
                    onRetry={(q, lang) => onSendQuestion(q, { targetLanguage: lang })}
                  />
                </div>
              );
            }

            const { payload } = item;
            if (payload.status === 'emergency') {
              return (
                <div key={item.id} ref={attachRef}>
                  <EmergencyCard payload={payload} strings={strings} />
                </div>
              );
            }
            if (payload.status === 'refused_dosage' || payload.status === 'refused_diagnosis') {
              return (
                <div key={item.id} ref={attachRef}>
                  <RefusalCard
                    payload={payload}
                    activeLanguage={activeLanguage}
                    onSelectQuestion={onSendQuestion}
                  />
                </div>
              );
            }
            if (payload.status === 'out_of_scope') {
              return (
                <div key={item.id} ref={attachRef}>
                  <OutOfScopeCard
                    payload={payload}
                    activeLanguage={activeLanguage}
                    onSelectTopic={onSendQuestion}
                  />
                </div>
              );
            }
            return (
              <div key={item.id} ref={attachRef}>
                <AnswerCard
                  payload={payload}
                  questionText={item.questionText}
                  suggestedLanguage={item.suggestedLanguage}
                  languages={languages}
                  strings={strings}
                  onReAskInLanguage={handleReAsk}
                />
              </div>
            );
          })}
        </div>
      )}

      {isLoading && (
        <div ref={latestCardRef}>
          <LoadingSkeleton strings={strings} isLongWait={isLongWait} />
        </div>
      )}
    </main>
  );
}
