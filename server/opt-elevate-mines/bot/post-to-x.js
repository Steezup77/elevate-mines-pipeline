const crypto = require('crypto');
const https = require('https');
const http = require('http');

const ACCOUNTS = {
  'sniq-creative': {ck:'YyyVRTwUyT4b8Z1qTmL43sNMH',cs:'gZ5VB1EnfZFNBCcarE2mYdkuozFYbUrk1Id3lZ1dnzIfNq5tDd',at:'2089024030250610688-RkBe96IWVF3cYIBBzFflG8S1Y1hVLN',as:'71fCD0jMlzNb8R7XvizyoajUulwrKv0uL3BX18cjvGgN3'},
  '4dbread': {ck:'DNi7FYQ7PWLxCao4u8hywFUqs',cs:'yFp98YmkAUBf5V9c54PdYmHvnaJTwsowB0twCIesGsetM0kf0t',at:'2038901499082756096-qiO1KTANvbh6ckDWjDyQv7H0pTUTWa',as:'zzc1OlQwQBz9Y5vSvs3yqadikCS7DQ94RtWxgXOZVxUkS'},
  'steveminescreative': {ck:'T4LGEQZMgw6Ky4u3WTFvOsTdo',cs:'xWFJreUGCUBAT0gcJ2CwGiJu2AsJH9mKFFHHD4gNkUS4SQtyeL',at:'842408176385433600-phVkP3EqctX6wbIfn3qg7iZ0J0dCw6G',as:'IaSpdDHDq1yDXJ2OMexRbPig1AF5jRc1SbMofqhhnIp3q'},
  'minesygee': {ck:'SaiCieO2vbMwbEsT1NoVhLbXA',cs:'Wv8UoBnj5uehM2vRldRAzEMBDsPIrH5bX9qIV5cLzDz13TeJlu',at:'2033126502674669569-YR0J5LJPlgEp8Fiu8NHx6itvb32zE3',as:'Y18RJiFZVSpUUZ2q7KCwC9rxlrUbarLBKxUPbTTQobiWA'}
};

function sign(method, url, params, cs, ts) {
  const sorted = Object.keys(params).sort().map(k => encodeURIComponent(k) + '=' + encodeURIComponent(params[k])).join('&');
  const base = method + '&' + encodeURIComponent(url) + '&' + encodeURIComponent(sorted);
  const key = encodeURIComponent(cs) + '&' + encodeURIComponent(ts);
  return crypto.createHmac('sha1', key).update(base).digest('base64');
}

function post(brand, text) {
  return new Promise((resolve, reject) => {
    const c = ACCOUNTS[brand];
    if (!c) return reject(new Error('Unknown brand: ' + brand));
    const url = 'https://api.twitter.com/2/tweets';
    const nonce = crypto.randomBytes(16).toString('hex');
    const ts = Math.floor(Date.now()/1000).toString();
    const op = {oauth_consumer_key:c.ck, oauth_nonce:nonce, oauth_signature_method:'HMAC-SHA1', oauth_timestamp:ts, oauth_token:c.at, oauth_version:'1.0'};
    op.oauth_signature = sign('POST', url, op, c.cs, c.as);
    const auth = "OAuth " + Object.keys(op).sort().map(k => encodeURIComponent(k) + '="' + encodeURIComponent(op[k]) + '"').join(", ");
    const body = JSON.stringify({text: text.substring(0,280)});
    const req = https.request({hostname:'api.twitter.com', path:'/2/tweets', method:'POST', headers:{'Authorization':auth,'Content-Type':'application/json','Content-Length':Buffer.byteLength(body)}}, res => {
      let d = '';
      res.on('data', chunk => d += chunk);
      res.on('end', () => { try { resolve({status:res.statusCode, body:JSON.parse(d)}); } catch(e) { resolve({status:res.statusCode, body:d}); } });
    });
    req.on('error', reject);
    req.write(body);
    req.end();
  });
}

http.createServer(async (req, res) => {
  if (req.method !== 'POST') { res.writeHead(405); res.end(); return; }
  let b = '';
  req.on('data', chunk => b += chunk);
  req.on('end', async () => {
    try {
      const data = JSON.parse(b);
      const result = await post(data.brand, data.text);
      res.writeHead(200, {'Content-Type':'application/json'});
      res.end(JSON.stringify({success: result.status < 300, status: result.status, data: result.body}));
    } catch(e) {
      res.writeHead(500, {'Content-Type':'application/json'});
      res.end(JSON.stringify({success:false, error:e.message}));
    }
  });
}).listen(3010, '127.0.0.1', () => console.log('X poster ready on port 3010'));
