#ifndef DJTT_OWNED_WALLET_H
#define DJTT_OWNED_WALLET_H
#include <stddef.h>
#include <stdio.h>
/* New current-owned result domain; older wallet/launch formats stay frozen. */
typedef struct DjttOwnedWallet {
 char bank[17],nonce[65],token[65],plan[65],initial[65],result[65],summary[65],receipt[65],next[65];
 unsigned menu,profile,match,cash_before,dp_before,cash_after,dp_after;
} DjttOwnedWallet;
static inline int djtt_owned_epoch_file(char *out,size_t size,const char *root,unsigned match,const char *leaf)
{
 if(!root||!*root||!match||match>100||!leaf)return 0;
 int length=snprintf(out,size,"%s/epoch-%04u/%s",root,match,leaf);
 return length>0&&(size_t)length<size;
}
int djtt_owned_wallet_parse(const char *,size_t,DjttOwnedWallet *);
/* Guest-thread only. Observe the original write before returning the result. */
void djtt_owned_wallet_observe(void);
int djtt_owned_wallet_step(void);
int djtt_owned_wallet_next_round(unsigned parent);
/* Immutable applied values, never permission to manufacture a result. */
int djtt_owned_wallet_applied(DjttOwnedWallet *out,char request[65]);
#endif
