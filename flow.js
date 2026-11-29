export const intended = 'Màá fi report náà ránṣẹ́ lọ́la.';
export const mistaken = intended.replace('lọ́la', 'lónìí');
export const incoming = 'Ìgbà wo ni wàá fi report náà ránṣẹ́?';
export class Conversation {
  phase = 'inbox';
  draft = '';
  reply = '';
  takes = 0;
  record() {
    if (!['inbox', 'review'].includes(this.phase)) return false;
    this.phase = 'recording';
    this.takes++;
    return true;
  }
  stop() {
    if (this.phase !== 'recording') return false;
    this.phase = 'processing';
    return true;
  }
  review(text) {
    if (this.phase !== 'processing') return false;
    this.draft = text.trim().normalize('NFC');
    this.phase = this.draft ? 'review' : 'inbox';
    return Boolean(this.draft);
  }
  confirm() {
    if (this.phase !== 'review') return false;
    this.reply = this.draft;
    this.phase = 'sent';
    return true;
  }
}
