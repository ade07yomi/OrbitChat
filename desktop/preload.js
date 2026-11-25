const {contextBridge,ipcRenderer}=require('electron');
contextBridge.exposeInMainWorld('orbit',{connect:o=>ipcRenderer.invoke('network:connect',o),send:m=>ipcRenderer.invoke('network:send',m),leave:()=>ipcRenderer.invoke('network:leave'),onEvent:cb=>ipcRenderer.on('network:event',(_,d)=>cb(d))});
