#include <jni.h>
#include <stdlib.h>
#include "_cgo_export.h"

JNIEXPORT jstring JNICALL Java_home_mochi_Tailnet_route(JNIEnv *env, jobject self, jstring dir, jstring destination) {
    const char *folder=(*env)->GetStringUTFChars(env,dir,NULL);
    const char *target=(*env)->GetStringUTFChars(env,destination,NULL);
    char *response=MochiRoute((char *)folder,(char *)target);
    (*env)->ReleaseStringUTFChars(env,dir,folder);
    (*env)->ReleaseStringUTFChars(env,destination,target);
    jstring result=(*env)->NewStringUTF(env,response);
    free(response);
    return result;
}
