uv run .\main.py --reload

{
  "input" : {
  "content": {
    "msg": "perform the following : Background : A Purchase Order (PO) is created by the Purchase Team for the procurement of materials or services. Once the vendor is finalized and commercial terms, including pricing, are agreed upon, the Purchase Order is prepared, reviewed, and approved by the Purchase Team. Upon approval, the PO is released to the selected vendor. The Purchase Order contains key details such as item description, quantity, rate, total amount, delivery date, delivery terms, and other relevant commercial conditions. Observation : As part of this review process, the rate mentioned in the released Purchase Order is compared with the prevailing market price of the respective item. If the market price is found to be significantly lower than the Purchase Order rate, the variance is highlighted and reported as an observation.",
    "uId" : "user-1",
    "rId" : "room-1",
    "mId" : "msg-1",
    "tId" : "thread-1",
    "utype" : "utype-1",
    "persona" : "temp"
  }
}
}




TODO

1. add blob storage apis
2. add session based file mapping for live analysis
   1. get files for a session
   2. load them dynamically (to explore)
   3. plan the analytics correctly (to explore)
   4. send update at every step -> via streams (to explore)
3. background process for analytics (in prod)
4. template based reporting (prod)
 
