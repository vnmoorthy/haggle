# Build the storefront in Shelled AI

1. At https://app.shelled.ai, check you're in the right account and redeem `WINTERHACK` for $100 in credits.
2. Start a new project, add `web/index.html` and `web/render.js` if it accepts files, and paste the prompt below with the real `API_URL`.
3. Run one real deal in the preview, then publish and copy the public link into the submission.

## Prompt

Build a one-page storefront called Haggle. It's the trading floor of a busy future spaceport. Give it a winter feel: the North Pole Spaceport on Christmas Eve. A launch company lists spare rocket capacity with a secret lowest price. A satellite team enters the listing code and the secret most they'd pay. Their AI agents bargain live on the page. Use the attached index.html and render.js as the starting point, and keep their wording, colors and behavior.

Connect it to our live API. Never show sample or made-up results.

- List an item: POST API_URL with {"action": "sell", "item": "...", "asking": 300000, "lowest": 220000}
- Start haggling: POST API_URL with {"action": "buy", "code": "LAUNC-4821", "most": 260000}
- See what's for sale: POST API_URL with {"action": "listings"}
- Each returns {"ref": "..."}. Then GET API_URL?ref=REF every 2 seconds. It returns {"moves": [{"who": "buyer" or "seller", "kind": "offer", "accept" or "walk", "price": 240000, "words": "..."}], "messages": ["Markdown"]}. Show each move as it arrives. The last message holds the result, and can include a picture.
- Errors come back as {"error": "message"}. Show that message.

Hide both secret prices while they're typed, clear them after sending, and never store or log them. Escape all text before turning Markdown into HTML. Only allow http and https links.

Add a section called "Who's working for you" listing Haggle Buyer, Haggle Seller and Deal Desk, then the creations we bought, with each creator's name. Leave those three names as clearly marked placeholders for me to fill in.

Add a pricing section: free while in beta. A fee of 2% per completed deal is planned. Label it "Coming soon" and don't add a payment form.

It must work on phones, be usable with a keyboard, and respect reduced-motion settings.
