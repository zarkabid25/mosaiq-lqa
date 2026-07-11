import toast, { Toaster } from 'react-hot-toast';

const notify = (msg) => toast(msg);
const successNotify = (msg) => toast.success(msg);
const errorNotify = (msg) => toast.error(msg);

const CustomToaster = () => {
   return (
       <Toaster
           position="top-right"
           reverseOrder={false}
       />
   )
}


export {  CustomToaster, notify, successNotify, errorNotify }