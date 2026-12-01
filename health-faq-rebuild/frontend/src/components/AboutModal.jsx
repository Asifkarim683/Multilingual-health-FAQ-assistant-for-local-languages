import { BookOpen } from 'lucide-react';
import { Modal } from './Modal';

export function AboutModal({ isOpen, strings, onClose, onOpenSources, returnFocusRef }) {
  return (
    <Modal
      isOpen={isOpen}
      title={strings.about_title}
      onClose={onClose}
      returnFocusRef={returnFocusRef}
    >
      <div className="space-y-4 text-[15px] leading-[24px] text-text">
        <p>{strings.about_body}</p>

        <div className="rounded-[8px] bg-surface-muted border border-border p-3 space-y-1 text-[14px] leading-[20px]">
          <p className="font-medium text-text">Privacy and safety commitments</p>
          <ul className="list-disc list-inside text-text-muted space-y-1">
            <li>Emergency, dosage, and diagnosis queries are handled locally without AI calls.</li>
            <li>No raw questions, names, or IP addresses are written to storage.</li>
            <li>Use the thumbs-down feedback action on any answer card to report an issue.</li>
          </ul>
        </div>

        <div>
          <button
            type="button"
            onClick={() => {
              onClose();
              onOpenSources();
            }}
            className="inline-flex items-center gap-2 min-h-[44px] px-4 rounded-[8px] bg-primary hover:bg-primary-hover text-white text-[15px] leading-[20px] font-medium transition-colors duration-150"
          >
            <BookOpen size={18} strokeWidth={1.75} />
            <span>{strings.sources_title}</span>
          </button>
        </div>
      </div>
    </Modal>
  );
}
