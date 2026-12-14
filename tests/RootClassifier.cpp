// SPDX-License-Identifier: GPL-3.0-or-later
#include "../startup/rootcheck/Classifier.h"
using namespace startup::roots;
namespace {
constexpr Text game=LR"(X:\Game)";
constexpr Text path=LR"(X:\Game\Data\Meshes\abc.ini)";
constexpr Reject check(Text p){return classify(game,p,p);}
static_assert(classify(game,L"",L"")==Reject::unknown);
static_assert(check(LR"(\\?\X:\Game\Data\x)")==Reject::extended);
static_assert(check(LR"(X:\Game2\Data\x)")==Reject::otherTree);
static_assert(check(LR"(x:\Game\Data\SKSE\x)")==Reject::baseCase);
static_assert(check(LR"(X:\Game\SKSE\x)")==Reject::otherTop);
static_assert(check(LR"(X:\Game\data\SKSE\x)")==Reject::dataCase);
static_assert(check(LR"(X:\Game\Data\x.ini)")==Reject::directChild);
static_assert(check(LR"(X:\Game\Data\\x.ini)")==Reject::depth);
static_assert(check(LR"(X:\Game\Data\Meshes\)")==Reject::trailing);
static_assert(check(LR"(X:\Game\Data\)")==Reject::trailing);
static_assert(classify(game,LR"(Data/meshes/abc.ini)",path)==Reject::inputShape);
static_assert(classify(game,LR"(Data//Meshes/abc.ini)",path)==Reject::innerSlash);
static_assert(check(LR"(X:\Game\Data\Meshes\CON.ini)")==Reject::badName);
static_assert(classify(game,L"Data/Meshes/abc.ini",path)==Reject::unknownShape);
}
int main(){return 0;}
