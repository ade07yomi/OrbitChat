const {app,BrowserWindow,ipcMain}=require('electron');
const net=require('net');
let win, socket=null, buffer='';
function create(){win=new BrowserWindow({width:1280,height:820,minWidth:980,minHeight:650,backgroundColor:'#0b1220',title:'OrbitChat',webPreferences:{preload:__dirname+'/preload.js',contextIsolation:true,nodeIntegration:false}});win.loadFile('index.html');}
app.whenReady().then(create);app.on('window-all-closed',()=>{if(process.platform!=='darwin')app.quit()});
function emit(data){if(win&&!win.isDestroyed())win.webContents.send('network:event',data)}
ipcMain.handle('network:connect',(_,opts)=>new Promise((resolve)=>{
 if(socket) socket.destroy(); buffer=''; socket=new net.Socket(); let settled=false;
 socket.connect(Number(opts.port),opts.host,()=>{socket.write(JSON.stringify({type:'join',username:opts.username})+'\n'); if(!settled){settled=true;resolve({ok:true})}});
 socket.on('data',chunk=>{buffer+=chunk.toString('utf8');let i;while((i=buffer.indexOf('\n'))>=0){const line=buffer.slice(0,i);buffer=buffer.slice(i+1);try{emit(JSON.parse(line))}catch{emit({type:'error',message:'Invalid server response.'})}}});
 socket.on('error',e=>{emit({type:'connection',status:'disconnected',message:e.message});if(!settled){settled=true;resolve({ok:false,error:e.message})}});
 socket.on('close',()=>{emit({type:'connection',status:'disconnected',message:'Connection closed'});socket=null});
}));
ipcMain.handle('network:send',(_,message)=>{if(!socket||socket.destroyed)return {ok:false};socket.write(JSON.stringify({type:'chat',message})+'\n');return {ok:true}});
ipcMain.handle('network:leave',()=>{if(socket&&!socket.destroyed){socket.write(JSON.stringify({type:'leave'})+'\n');socket.end()}return {ok:true}});
