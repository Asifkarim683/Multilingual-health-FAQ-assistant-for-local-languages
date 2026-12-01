export function QuickTopicsBar({ topics, disabled, wrap = false, onSelectTopic }) {
  if (!topics || topics.length === 0) return null;

  return (
    <div
      className={`flex items-center gap-2 pb-2 ${
        wrap ? 'flex-wrap' : 'overflow-x-auto no-scrollbar'
      }`}
      aria-label="Quick health topics"
    >
      {topics.map((topic) => (
        <button
          key={topic.label}
          type="button"
          disabled={disabled}
          onClick={() => onSelectTopic(topic.question)}
          className="h-9 px-3 rounded-full bg-surface-muted text-text border border-transparent hover:bg-primary-soft hover:border-primary-border hover:text-primary disabled:opacity-50 whitespace-nowrap text-[14px] leading-[20px] font-medium transition-colors duration-150 shrink-0"
        >
          {topic.label}
        </button>
      ))}
    </div>
  );
}
