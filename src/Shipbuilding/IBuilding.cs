using Vintagestory.API.Common;

namespace Hansa
{
    /// <summary>What materials are put into: a site on the slip, or a ship being fitted out afloat.</summary>
    public interface IBuilding
    {
        IWorldAccessor World { get; }
        SiteState Progress { get; }
        /// <summary>Server: the state was changed; keep, send and follow it.</summary>
        void Changed();
    }
}
