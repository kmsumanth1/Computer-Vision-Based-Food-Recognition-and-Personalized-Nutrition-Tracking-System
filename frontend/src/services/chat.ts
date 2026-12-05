import api from './api';

export interface ChatTurn {
  role: 'user' | 'assistant';
  content: string;
}

export const chatService = {
  /** Sends a message (plus recent history) to the RAG chatbot and returns its reply. */
  async send(message: string, history: ChatTurn[]): Promise<string> {
    const { data } = await api.post<{ reply: string }>(
      '/chat',
      { message, history },
      {
        headers: { 'X-Timezone': Intl.DateTimeFormat().resolvedOptions().timeZone },
        timeout: 60_000,
      },
    );
    return data.reply;
  },
};