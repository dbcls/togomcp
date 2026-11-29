# Trial example DOM integration tests

These optional Node.js tests run the committed widget bundle and page integration
in jsdom against a mock hub. No model or MCP requests leave the process.
Use a current Node.js version supported by jsdom 29.

```sh
npm install --prefix /tmp/togomcp-browser-tests --no-save jsdom@29
NODE_PATH=/tmp/togomcp-browser-tests/node_modules node --test tests/browser/trial_examples.test.cjs
```

The tests cover the three original prompts in both languages, discovery before
submission, duplicate clicks, busy controls, draft replacement/cancellation,
drafts edited during loading, missing tools, and the conversation submission cap.
