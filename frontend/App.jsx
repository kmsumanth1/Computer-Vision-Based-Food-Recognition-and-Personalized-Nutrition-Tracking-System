// MERGE, don't overwrite: add only the lines marked  // <-- ADD
import ChatBot from "./components/ChatBot"; // <-- ADD

function App() {
  // const user = ...  your existing logged-in user state
  return (
    <>
      {/* ... your existing routes / pages ... */}

      <ChatBot userId={1 /* <-- replace 1 with the logged-in user's id */} /> {/* <-- ADD */}
    </>
  );
}

export default App;