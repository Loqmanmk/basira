import type { ConnectionHandlers, ConnectionPort } from "../features/session/assistant";
import { helloMessage, parseServerMessage } from "./protocol";

/** WebSocket close code for "this data cannot be accepted". */
const UNSUPPORTED_DATA = 1003;

interface SocketLike {
  binaryType: string;
  onopen: (() => void) | null;
  onmessage: ((event: { data: unknown }) => void) | null;
  onclose: ((event: { code: number }) => void) | null;
  send(data: string | ArrayBuffer): void;
  close(code?: number): void;
}

type SocketClass = new (url: string) => SocketLike;

/**
 * Opens the connection and sends the pairing code as the first message, never in the address.
 * A message that is not valid ends the connection: it is never silently ignored.
 */
export function openConnection(
  url: string,
  token: string,
  handlers: ConnectionHandlers,
  Socket: SocketClass = WebSocket as unknown as SocketClass,
): ConnectionPort {
  const socket = new Socket(url);
  socket.binaryType = "arraybuffer";
  let ended = false;

  const end = (code: number) => {
    if (!ended) {
      ended = true;
      handlers.onClosed(code);
    }
  };

  socket.onopen = () => {
    socket.send(helloMessage(token));
  };
  socket.onmessage = (event) => {
    const message = typeof event.data === "string" ? parseServerMessage(event.data) : null;
    if (message === null) {
      socket.close(UNSUPPORTED_DATA);
      end(UNSUPPORTED_DATA);
      return;
    }
    handlers.onMessage(message);
  };
  socket.onclose = (event) => {
    end(event.code);
  };

  return {
    send(frame) {
      socket.send(frame);
    },
    close() {
      // Closed by the phone on purpose: nothing to report back.
      ended = true;
      socket.close();
    },
  };
}
