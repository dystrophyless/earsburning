## Goal

The owner asks for changes in business terms and leaves the development process to the team. Today the owner must be at the computer to see what a chat is waiting for, and the Telegram path is paused and follows older rules. After this change, Telegram and a computer chat behave the same. The owner can start requests from Telegram, is told there when any earsburning chat waits for them, answers there with text, voice, buttons or pictures, and can write about any open work, wherever it was started.

## Acceptance criteria

- [ ] A Telegram text or confirmed voice request starts its own chat, including while other requests are in progress, and follows the same order and no-approval rules.
- [ ] Telegram shows the same kinds of messages as a computer chat, including design pictures that can be approved or sent back.
- [ ] A Telegram message never authorizes spending, irreversible deletion, outward sending or a check bypass, and messages from anyone but the owner are ignored.
- [ ] When any chat, including one started on the computer, waits for the owner, the question arrives in Telegram with the name of the work, and a reply to that message reaches that chat, even with several chats waiting.
- [ ] Nothing is sent to Telegram for progress; only when the owner is awaited or work is finished.
- [ ] A question from any chat that received a request, started on the computer or from Telegram, arrives in Telegram with the feature named, and the answer given there reaches that chat.
- [ ] A reply to a bot message goes to the chat that sent it; a plain message that could belong to several chats makes the bot ask which one, or whether it is a new request, and nothing is guessed.
- [ ] The owner can list open work in Telegram and write to any of it, including work started on the computer.
- [ ] A question answered on the computer is not answered again from Telegram, and the owner sees that it is closed.
- [ ] In Telegram, a question with options shows them as buttons, and the owner can also answer in their own words.
- [ ] The owner can send photos and screenshots, with or without a caption, including marked-up copies of pictures the team sent; they reach the chat they answer, which reads them.
- [ ] Photos from anyone but the owner are ignored, and received photos stay on the laptop and are never published to the repository.
- [ ] With no open work, a plain message starts a new request without a question; with open work, a plain message that is not a reply or a button press is neither delivered nor started until the owner chooses.
- [ ] A voice message, whether a request or an answer, is used only after the owner confirms the recognized text.
- [ ] A message is not refused merely because it mentions release, deploy or merge.
- [ ] When the owner writes to a chat from Telegram, that chat's answer arrives in Telegram.
- [ ] For work started on the computer or from Telegram, the "This is what I understood" summary and the final result (finished, stopped, or failed to reach the site) each arrive in Telegram once.
- [ ] A question arrives in Telegram when it arises, even while the computer chat is still holding it back because other work is running, and once answered in Telegram it is not asked again on the computer.
- [ ] When several questions are asked at once, each arrives with its work named, and each answer reaches the chat matched to its own question.
- [ ] A question about spending, irreversible deletion or outward sending arrives in Telegram saying it can be approved only on the computer, offers no approving button, and no Telegram reply to it counts as approval.
- [ ] A chat waiting for permission to run an action sends a notice naming the work, and nothing sent from Telegram grants the permission.
- [ ] Every chat that receives a request and every chat that runs a feature uses the automatic safety check and never a model provider without it, whether the work was started on the computer or from Telegram.
- [ ] A chat that receives a request or runs a feature, and has full access or a model provider without the automatic safety check, does not start managed work and says what must be changed first.
- [ ] Helper chats that perform a role keep the existing permission and model policy, including full access where their provider has no automatic safety check, also for work started from Telegram.
- [ ] A waiting chat that has full access sends only a notice to answer on the computer, and no Telegram message, button press or photo is delivered into it.
- [ ] No daily request limit and no helper chat limit applies to Telegram requests, and Telegram work never causes a computer chat to be refused, stopped or archived.
- [ ] The Telegram connection starts when bb starts and stops when bb stops, with no command from the owner; if bb crashes or is force-closed, it stops within one minute.
- [ ] The Telegram connection restarts after it crashes, never runs twice at the same time, and when it cannot start, the computer shows that Telegram is not connected and why.
- [ ] After the connection has been off, questions still open are delivered, questions already closed are not, and messages delivered earlier are not repeated.
- [ ] If an owner message cannot be delivered to its chat, or delivery is uncertain, the owner is told and it is not resent automatically.
- [ ] When a chat has been replaced after a failure, replies and new messages about its work reach the replacement.
- [ ] The list of open work includes work that no chat is currently running, and writing to such work starts a chat for it.
- [ ] The process rules and the phone documentation describe this behavior, and the notices that the phone path is paused are removed.
- [ ] In the "Parallel features" check step of the process rules, only delivery or cancellation removes an Issue from the work record; a waiting feature stays recorded.

## Out of scope

- Changes to what the product itself does, apart from finishing already open work under the backlog part (#386).
- Buying new services, plans or capacity.
- Limits on the existing model subscriptions that run the team's chats.
- Approval or notification rules in other projects.
- Recovering data from the lost cloud account.
- Undoing database changes automatically during a rollback.
- Approving permission requests, spending, irreversible deletion or outward sending from Telegram.
- Delivering or receiving messages while the laptop is off or bb is not running.
- Copying a computer chat's ordinary replies or progress to Telegram.
- Video and files other than photos and screenshots.
- Telegram users other than the owner, and group chats.

## Constraints

- The owner accepts that a bug can reach the live site with no person looking at it, and that rollback does not revert database changes.
- One Issue, one branch and one pull request per part. Commit, authorship and ownership rules stay as they are.
- Public files, Issues and pull requests contain no keys, private paths, personal addresses, private conversation text or account names.
- Agents do not use the owner's signed-in sessions to create keys, change limits or buy anything. A provider limit does not protect against this, so it remains a rule.
- A chat that Telegram can reach never runs with unrestricted access.
- No Telegram message is delivered straight into a helper chat that performs a role; what the owner said reaches it only through the chat that runs the work.
- Authors and reviewers remain different models.
- The dispatcher only takes requests, orders work and reports. Delegated roles do the work, to stay within subscription limits.
- Until production is set up, merged work is not described as live.
- The owner chose to have no daily request limit and no helper chat limit for Telegram.
- Telegram messages that appear to hold a secret or private data are not used, and nothing sent to Telegram contains keys, private paths, personal addresses or account names.
- The bot credential and the owner's Telegram identity are kept outside the repository, logs and chats.
- Received photos are never committed, attached to Issues or pull requests, or sent outward by the team. A chat that reads one handles it like any other chat attachment.
- One-time actions only the owner can perform, such as creating the Telegram bot, are given to the owner in one short plain-language list.

Track: standard
UI class: none
Owner pictures: no
